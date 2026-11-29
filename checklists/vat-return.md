# VAT return checklist (Making Tax Digital)

Owner: **CaptureBot** prepares; **LedgerLead** reviews; **FilingBot** submits after approval. One copy per VAT period. Store in `07-vat/<FY>/<period>/`.

**Approval gate:** no VAT return is submitted and no VAT is paid until the **client or Frank** has approved the figures in writing.

## Scheme and threshold reference (GOV.UK, checked 28 November 2026; see SOURCES 25 and 36)

| Item | Rule |
| --- | --- |
| Registration threshold | Taxable turnover over **£90,000** in the last 12 months, or expected to exceed it in the next 30 days |
| Return and payment deadline | Usually **1 calendar month and 7 days** after the period end (payment must clear by then) |
| MTD | Virtually all VAT-registered businesses must keep digital records and file via functional compatible software (VAT Notice 700/12, 700/22) |
| Flat Rate Scheme | Join if VAT taxable turnover is **£150,000** or less (excluding VAT); no input VAT reclaim except certain capital assets over £2,000 |
| Cash Accounting | Join if estimated taxable turnover **£1.35m** or less; must leave above **£1.6m**; not with Flat Rate |
| Annual Accounting | Join if estimated taxable turnover **£1.35m** or less; must leave above **£1.6m** |
| Domestic reverse charge (construction) | Applies to standard/reduced-rated CIS construction services between VAT-registered businesses, unless the customer is an end user or intermediary |
| Record retention | 6 years (10 years for OSS / historic MOSS) — see [../archive/RETENTION-POLICY.md](../archive/RETENTION-POLICY.md) |

| Field | Value |
| --- | --- |
| Client | *[from intake]* |
| VRN | *[from `01-permanent/tax-references/VAT-registration.md` — do not invent]* |
| Scheme | Standard / Cash / Flat Rate (sector %) / Annual / Retail / Margin |
| Period (start – end) | |
| Due date (filing and payment) | |
| Prepared by | |
| Approved by (client or Frank), date, method | |

## A. Records

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| A1 | Month-end closes for every month in the period are signed off (bank recs signed) | CaptureBot, LedgerLead | | |
| A2 | Every sale and purchase in the period has a VAT code and a source document path | CaptureBot | | |
| A3 | Digital links only between spreadsheets/software (no manual re-keying in the MTD chain) | CaptureBot | | |
| A4 | Cash accounting: VAT recognised on payment date; Flat Rate: correct sector % and first-year 1% discount if applicable | CaptureBot | | |
| A5 | Reverse-charge supplies (construction DRC, imported services) shown on both output and input sides | CaptureBot | | |
| A6 | Postponed import VAT statements downloaded and agreed | CaptureBot | | |
| A7 | Partial exemption calculation if any exempt supplies | LedgerLead | | |
| A8 | Bad-debt relief claims meet the 6-month and write-off conditions | CaptureBot, LedgerLead | | |
| A9 | Errors from earlier periods: within the error-correction limits add to this return, otherwise prepare a separate disclosure for approval | LedgerLead | | |

## B. Box workings (VAT Notice 700/12)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| B1 | Box 1 VAT due on sales and other outputs | CaptureBot | | |
| B2 | Box 2 VAT due on acquisitions from the EU (Northern Ireland goods only) | CaptureBot | | |
| B3 | Box 3 total of boxes 1 and 2 | CaptureBot | | |
| B4 | Box 4 VAT reclaimed on purchases and other inputs | CaptureBot | | |
| B5 | Box 5 net VAT to pay or reclaim | CaptureBot | | |
| B6 | Boxes 6–9 net values of sales, purchases and NI–EU goods movements | CaptureBot | | |
| B7 | Agree box 5 to the VAT control account in the ledger | CaptureBot | | |

## C. Review, approval, submission

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| C1 | LedgerLead reviews workings, variance to prior period and unusual items | LedgerLead | | |
| C2 | **Approval gate:** client or Frank approves the return and the payment amount | Client or Frank | | |
| C3 | FilingBot submits via MTD software; stores the HMRC receipt in `07-vat/` | FilingBot | | |
| C4 | Client pays (or confirms Direct Debit) by the due date | Client or Frank | | |
| C5 | Post the VAT liability journal and clear the period VAT control | CaptureBot | | |
