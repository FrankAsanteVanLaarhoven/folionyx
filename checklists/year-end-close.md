# Year-end close checklist

Use one copy of this checklist per client per financial year. Do not invent figures, comparatives, stock counts, or tax balances. Complete month-end close for period 12 (or the final month) first, then this checklist.

**Approval gate (mandatory):** nothing is **filed, sent, paid or submitted** — including Companies House accounts, the CT600, Corporation Tax payments, confirmation statements, or any other HMRC or registry submission — until the **client or Frank** has approved. LedgerLead sign-off is not a substitute for that gate.

Copy the completed checklist into `10-year-end/<FY>/review-and-approvals/`.

| Field | Value |
| --- | --- |
| Client | *[from intake — do not invent]* |
| Legal form | |
| Accounting reference date / year end | |
| Framework (FRS 105 / FRS 102 / IFRS) | |
| First accounts? | Yes / No |
| Private or public company (or other) | |
| Audit required / ForensicBot instructed? | Yes / No |
| VAT scheme / OSS or historic MOSS | |
| Payroll operated in the year? | Yes / No |
| Accounts filing due date | |
| Corporation Tax payment due date | |
| CT600 due date | |
| Next CS01 due date (may not align to year end) | |
| Prepared by | |
| LedgerLead sign-off date | |
| Client or Frank approval (date, person, method) | |

## Statutory deadlines (confirm on current official guidance)

Sources: GOV.UK *Accounts and tax returns for private limited companies*; Companies House accounts guidance (updated 23 October 2026); GOV.UK *Pay your Corporation Tax bill*; GOV.UK *Confirmation statement*. See [../SOURCES.md](../SOURCES.md).

| Obligation | Standard deadline | Notes |
| --- | --- | --- |
| Companies House accounts — private company | **9 months** after the accounting reference date | The period of months ends on the corresponding date, or the last day of the month if the ARD is month-end. |
| Companies House accounts — public company | **6 months** after the ARD | |
| First accounts — private company | Usually **21 months** from incorporation, or **3 months** from the ARD, whichever is longer, where the first accounts cover more than 12 months | Use the Companies House guidance for short first periods. The overview table on GOV.UK also states 21 months after the date of registration. |
| First accounts — public company | Usually **18 months** from incorporation, or 3 months from the ARD, whichever is longer, where first accounts cover more than 12 months | |
| Corporation Tax **payment** (profits up to the instalment threshold) | **9 months and 1 day** after the end of the accounting period | The threshold was stated as taxable profits of up to **£1.5 million** on GOV.UK when this pack was written. Associated-company and related-51% group rules can change who pays by instalments — check current guidance. Paying later can attract interest. |
| Company Tax Return (**CT600**, with iXBRL accounts/computations as required) | **12 months** after the end of the accounting period | Payment is often due before the return. Work out the tax in time to pay at 9 months + 1 day. |
| Confirmation statement (**CS01**) | At least every **12 months**; may be filed up to **14 days** after the review period ends | Review period runs from the last confirmation-statement date, or from incorporation for the first statement. Diary this separately from the year end. Fees can change (official page stated £50 online / £110 by post on 28 November 2026). |

If a deadline falls on a Sunday or bank holiday, Companies House guidance still requires accounts to be delivered by that date. Do not cut the diary close to the deadline: a rejected filing does not extend the time.

From April 2028, Companies House has stated that all companies must file accounts in iXBRL using commercial software. Confirm the current official position when planning the filing method.

---

## Owners

CaptureBot (data entry) · FilingBot (HMRC / Companies House company filings) · ForensicBot (audit / forensic) · ForecastBot · FundingBot · SocialCommerceBot · PayrollBot (payroll, pensions, HR records) · TaxBot (directors' Self Assessment and personal tax) · LedgerLead (sign-off) · **Client or Frank (approval gate)**

---

## 1. Completeness of the year

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 1.1 | Confirm all twelve (or fewer, for a short period) month-end closes are complete, including bank-rec sign-off for each month | CaptureBot, LedgerLead | | |
| 1.2 | Confirm the archive for the year is complete (series 03–07, 14, 99) and that open `DOC-MISSING` flags are cleared or accepted in writing | CaptureBot | | |
| 1.3 | Reconcile platform / social-commerce annual reports to income, fees, and bank payouts | SocialCommerceBot, CaptureBot | | |
| 1.4 | Pull a draft trial balance and agree it to the signed period-12 TB plus any journals posted after month-end | CaptureBot | | |

## 2. Cut-off, stock, assets and estimates

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 2.1 | Sales and purchase cut-off: invoices, goods and tax points around the year end are in the correct period | CaptureBot, LedgerLead | | |
| 2.2 | Stock count and valuation (if the business holds stock). Use client count evidence; do not invent quantities or values. Keep count sheets in `10-year-end/<FY>/stock-and-cut-off/` | CaptureBot | | |
| 2.3 | Update the fixed-asset register: additions, disposals, and proceeds. Each addition points to an invoice path. Review capital versus repairs | CaptureBot, LedgerLead | | |
| 2.4 | Post (or finalise) depreciation and amortisation for the year in line with agreed policy — do not invent useful lives | CaptureBot | | |
| 2.5 | Final accruals and prepayments, including professional fees, rent, interest, holiday pay (if accounted for under the chosen framework), and income received in advance | CaptureBot | | |
| 2.6 | Review aged debtors; book agreed bad debts only with evidence. VAT bad-debt relief only if the statutory conditions are met | CaptureBot, LedgerLead | | |
| 2.7 | Bank, loan, HP/lease and credit-card confirmations or year-end statements agreed to the ledger | CaptureBot | | |
| 2.8 | Directors' loan, related-party and undeclared personal items review (overdrawn DLA has tax consequences — raise, do not guess the charge) | CaptureBot, LedgerLead | | |
| 2.9 | Provisions and contingencies: recognise only where the framework requires it. FRS 105 has a restricted model — do not import FRS 102/IFRS treatments by default | LedgerLead | | |
| 2.10 | Going-concern and post-balance-sheet events review, documented | LedgerLead, ForecastBot | | |

## 3. Payroll, pensions and VAT for the year

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 3.1 | Agree payroll expense and control accounts to RTI reports for the year; resolve variances | PayrollBot, CaptureBot | | |
| 3.2 | Confirm automatic-enrolment contributions and records (keep most AE records 6 years; opt-outs 4 years); confirm re-enrolment date if due | PayrollBot | | |
| 3.3 | Diary P11D / benefits and any residual payroll-year tasks that fall after the company year end (P60 by 31 May, P11D/P11D(b) by 6 July, Class 1A payment by 22 July electronic) | PayrollBot | | |
| 3.3a | Holiday-pay accrual and any statutory-pay balances supplied for 2.5; minimum-wage spot check documented | PayrollBot | | |
| 3.3b | Hand director salary, dividends voted/paid, benefits-in-kind and DLA position to TaxBot for each director's SA100 | TaxBot, PayrollBot | | |
| 3.4 | Reconcile the VAT account for all periods in the financial year to submitted (or draft) returns and to the ledger. Identify any error-correction needed — do not submit a correction without the approval gate | CaptureBot, LedgerLead | | |

## 4. Corporation tax computation and CT600

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 4.1 | Prepare the corporation-tax computation from the agreed accounts, with each adjustment referenced to a working-paper path | CaptureBot, LedgerLead | | |
| 4.1a | Update the fixed asset register ([../templates/fixed-asset-register.csv](../templates/fixed-asset-register.csv)) and capital allowances pools; AIA is £1m per period (pro rata for short periods) | CaptureBot, LedgerLead | | |
| 4.2 | Consider capital allowances, R&D, losses, group relief, transfer pricing or other adjustments only where evidence and eligibility exist. Do not invent claims | LedgerLead | | |
| 4.3 | Compute the tax payable (or repayable) and the payment date (9 months + 1 day, or instalment dates if they apply) | LedgerLead | | |
| 4.4 | Draft the CT600 and the iXBRL accounts/computations pack | FilingBot, LedgerLead | | |
| 4.5 | LedgerLead reviews the computation and return | LedgerLead | | |

## 5. Statutory accounts

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 5.1 | Prepare accounts in the agreed framework, using the matching chart of accounts and the correct statutory format (FRS 105 Section C formats; FRS 102 Companies Act Format 1 or the permitted small-entity alternative; IFRS / IAS 1) | LedgerLead | | |
| 5.2 | Agree the accounts to the final trial balance and to the tax computation | LedgerLead | | |
| 5.3 | If small-company abridged or filleted filing is proposed, confirm current eligibility and any member-consent requirement. (As at 23 October 2026, Companies House stated that abridged accounts and filleting remain available after 1 April 2028; still confirm at the time of filing.) | LedgerLead | | |
| 5.4 | If an audit or independent review is required, hand the file to ForensicBot and complete section 6 before approval | LedgerLead, ForensicBot | | |
| 5.5 | Prepare the iXBRL accounts file that will be used for Companies House and, where required, HMRC | FilingBot | | |

## 6. Audit or forensic review (N/A if not instructed)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 6.1 | Planning, materiality and risk assessment filed in `11-audit-forensic/` | ForensicBot | | |
| 6.2 | Testing with paths back to source documents; clear all points or record unadjusted items | ForensicBot | | |
| 6.3 | Issue the report / management letter; LedgerLead considers adjustments | ForensicBot, LedgerLead | | |

## 7. Forecasts, funding and going concern (as in scope)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 7.1 | Update the post-year-end forecast used in the going-concern assessment | ForecastBot | | |
| 7.2 | Year-end covenant tests, facility headroom, and any refinance diary | FundingBot | | |

## 8. Companies House confirmation statement (if due in the close cycle)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 8.1 | Check the CS01 review-period end and filing deadline (14 days after). This often does not fall on the accounting year end | FilingBot | | |
| 8.2 | Review officers, PSC, registered office, SIC, statement of capital and shareholder information against official records and client instructions. Do not invent changes | FilingBot, LedgerLead | | |
| 8.3 | Prepare CS01 for approval; file only after the approval gate, then store the acknowledgement | FilingBot | | |

## 9. LedgerLead sign-off

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 9.1 | Full-file review: accounts, tax computation, CT600, iXBRL, VAT year reconciliation, payroll, bank recs, asset register, stock, related parties, going concern, open points | LedgerLead | | |
| 9.2 | Confirm retention flags for the year (standard 6 years from period end; 10 years if OSS/MOSS; capital-asset life; any enquiry hold) | LedgerLead | | |
| 9.3 | Sign off the year-end pack, or list blockers | LedgerLead | | |

## 10. Approval gate — then file, send, pay or submit

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 10.1 | Send the accounts, tax computation, proposed CT payment, CT600, and any CS01 or other filings to the client or Frank | LedgerLead | | |
| 10.2 | Record written approval of each item, or record refusal / requested changes. **If approval is not given, stop.** | Client or Frank | | |
| 10.3 | After approval, FilingBot files the accounts at Companies House (by the 9-month private / 6-month public deadline, or the first-accounts deadline) and stores the acknowledgement | FilingBot | | |
| 10.4 | After approval, pay Corporation Tax by 9 months + 1 day (or the instalment dates) and store the payment receipt | FilingBot | | |
| 10.5 | After approval, submit the CT600 (and iXBRL attachments) by the 12-month deadline and store the HMRC acknowledgement | FilingBot | | |
| 10.6 | After approval, file CS01 or any other approved submission; store acknowledgements | FilingBot | | |

---

## Approval record

LedgerLead sign-off: ______________________ date: __________

Client or Frank approval: ______________________ date: __________

Items expressly approved (tick only those approved):

- [ ] Statutory accounts to be filed at Companies House
- [ ] Corporation Tax payment of the amount shown in the approved computation
- [ ] CT600 and iXBRL pack to HMRC
- [ ] Confirmation statement
- [ ] Other (specify):

Items not approved, and action to be taken:
