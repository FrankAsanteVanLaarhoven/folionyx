# Self Assessment checklist (SA100 individuals, SA800 partnerships)

Owner: **TaxBot**, with FilingBot for HMRC channel access and PayrollBot for P60/P11D data. One copy per person per tax year. Store in `archive/<individual-slug>/11-tax-return/<TY>/`.

**Approval gate:** no return is submitted, no payment-on-account reduction (SA303) is made, and no payment is made until the **taxpayer** (or Frank, where the taxpayer has delegated in writing) approves the final computation.

## Deadlines for tax year 2025 to 2026 returns (GOV.UK, checked 28 November 2026; SOURCES 30–33)

| Obligation | Date |
| --- | --- |
| Tell HMRC you need to file (new or returning) | 5 October 2026 |
| Paper return | 31 October 2026 |
| Online return if tax is to be collected through PAYE code (under the coding-out limit) | 30 December 2026 |
| Online return | **31 January 2027** |
| Balancing payment 2025/26 + 1st payment on account 2026/27 | **31 January 2027** |
| 2nd payment on account 2026/27 | **31 July 2027** |
| Late filing penalties | £100 immediately; after 3 months £10/day up to £900; after 6 and 12 months 5% of tax due or £300 if greater |
| Late payment penalties | 5% of unpaid tax at 30 days, 6 months and 12 months, plus interest |
| Payments on account not required | Last year's SA liability under £1,000, or more than 80% collected at source |

## Making Tax Digital for Income Tax (sole traders and landlords)

| Qualifying income (self-employment + property, gross) | Must use MTD from |
| --- | --- |
| Over £50,000 in 2024/25 | 6 April 2026 (already live) |
| Over £30,000 in 2025/26 | 6 April 2027 |
| Over £20,000 in 2026/27 | 6 April 2028 |

Quarterly update deadlines (cumulative from 6 April): **7 August, 7 November, 7 February, 7 May**. No penalty points for late quarterly updates in 2026/27; points-based penalties (4 points → £200) apply after. Partnerships: timeline not yet set by HMRC.

| Field | Value |
| --- | --- |
| Taxpayer | *[from individual intake — do not invent]* |
| UTR / NI number | *[from `01-permanent/` — never in file names]* |
| Tax year | |
| Return type | SA100 / SA800 / SA900 (trusts — out of scope unless agreed) |
| Supplementary pages | SA102 employment · SA103S/F self-employment · SA104 partnership · SA105 property · SA106 foreign · SA108 capital gains · SA109 residence · other |
| MTD for Income Tax in scope? | Yes (from date) / No / Exempt |
| Agent authorisation in place? | Yes / No |
| Prepared by (TaxBot) | |
| Reviewed by (LedgerLead) | |
| Approved by taxpayer (date, method) | |

## A. Engagement and identity

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| A1 | Engagement letter signed and AML/CDD complete ([../templates/engagement-letter.md](../templates/engagement-letter.md), [../templates/aml-kyc-cdd.md](../templates/aml-kyc-cdd.md)) | LedgerLead | | |
| A2 | Agent authorisation for SA (and MTD ITSA if in scope) active | FilingBot | | |
| A3 | Prior-year return, statement of account and payments on account obtained | TaxBot | | |

## B. Income and gains (each item needs a source document path)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| B1 | Employment: P60, P11D, P45 — from PayrollBot where the client is ours; agree to HMRC data | TaxBot, PayrollBot | | |
| B2 | Self-employment: accounts or MTD-cumulative figures, basis-period (tax-year basis) check, capital allowances, CIS deductions suffered | TaxBot | | |
| B3 | Property: rents, allowable costs, finance-cost restriction (basic-rate credit), jointly owned property split | TaxBot | | |
| B4 | Partnership: share of profit from the SA800 / partnership statement | TaxBot | | |
| B5 | Savings interest, dividends (including from the client's own company — agree to board minutes and vouchers) | TaxBot | | |
| B6 | Capital gains: disposals, costs, reliefs; check whether 60-day UK residential property return already filed | TaxBot | | |
| B7 | Foreign income and residence (SA106 / SA109) | TaxBot | | |
| B8 | Pension contributions, Gift Aid, student loan, High Income Child Benefit Charge | TaxBot | | |

## C. Compute, review, approve, file

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| C1 | Draft computation in software; reconcile to HMRC's calculation | TaxBot | | |
| C2 | Payments on account for next year; consider SA303 reduction only with evidence | TaxBot | | |
| C3 | LedgerLead review | LedgerLead | | |
| C4 | **Approval gate:** taxpayer approves the return and declaration | Client or Frank | | |
| C5 | Submit online by 31 January; store the submission receipt and HMRC calculation | TaxBot, FilingBot | | |
| C6 | Send payment reminder (balancing + POA) — taxpayer pays; TaxBot never pays | TaxBot | | |
| C7 | Diary 31 July POA, next 5 October / 31 January, and MTD quarterly dates | TaxBot | | |
