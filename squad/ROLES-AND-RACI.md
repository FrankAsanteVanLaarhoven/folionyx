# Squad roles and RACI

**R** responsible (does the work) · **A** accountable (signs off) · **C** consulted · **I** informed. The **approval gate** (client or Frank) sits above every filing, submission, payment or outbound communication — no agent may bypass it.

## Agents

| Agent | Role | Never does |
| --- | --- | --- |
| **LedgerLead** | Squad lead: technical review, close sign-off, client relationship, AML/CDD, approval requests | File or pay without approval |
| **CaptureBot** | Data entry and bookkeeping: documents, bank feeds, sales/purchase ledgers, reconciliations, VAT workings | Submit returns |
| **FilingBot** | HMRC and Companies House company filings: VAT (MTD), CT600 + iXBRL, accounts, CS01 | File before approval is logged |
| **PayrollBot** | Payroll and HR: PAYE/RTI, payslips, auto-enrolment, statutory pay, P45/P60/P11D, CIS, starters/leavers, NMW checks, HR records | Release pay or submit RTI before approval |
| **TaxBot** | Personal tax: SA100 and supplementary pages, SA800, payments on account, MTD for Income Tax quarterly updates, HMRC registration for SA | Pay or submit before taxpayer approval |
| **ForensicBot** | Audit, assurance, forensic and due-diligence reviews | Act without a separate engagement |
| **ForecastBot** | Budgets, forecasts, cash flow, EBITDA, valuation, going-concern support | Present forecasts as fact |
| **FundingBot** | Loans, credit, leasing, grants, covenant monitoring | Sign or submit applications without approval |
| **SocialCommerceBot** | Marketplace, social and messaging sales: platform reports, payouts, invoices | Change platform settings or pricing |
| **Client or Frank** | Approval gate | — |

## RACI by process

| Process | LedgerLead | CaptureBot | FilingBot | PayrollBot | TaxBot | ForensicBot | ForecastBot | FundingBot | SocialCommerceBot | Client / Frank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Client intake, engagement letter, AML/CDD | A/R | I | I | I | C | – | – | – | – | Approve |
| Switching to Folionyx from Xero/QuickBooks | A | R | C | C | – | – | – | – | C | Approve cut-over |
| Month-end close | A | R | C | R (payroll) | I | C | C | C | R (platforms) | Approve outputs |
| Bank reconciliation | A (signs) | R | – | – | – | – | – | – | C | I |
| VAT return | A | R | R (submit) | – | – | – | – | – | C | Approve |
| Payroll run and RTI | A | C (journal) | I | R | I | – | – | – | – | Approve |
| CIS monthly return | A | C | I | R | C | – | – | – | – | Approve |
| Year-end accounts | A/R | R | R (iXBRL, file) | C | C | C | C | C | C | Approve |
| Corporation Tax / CT600 | A | R | R | – | C | – | – | – | – | Approve |
| Confirmation statement | A | – | R | – | – | – | – | – | – | Approve |
| Self Assessment (SA100/SA800) | A | C | C | C (P60/P11D) | R | – | – | – | – | Taxpayer approves |
| MTD for Income Tax quarterly updates | A | C | C | – | R | – | – | – | – | Taxpayer approves |
| Management accounts | A | R | – | C | – | – | R (forecast) | R (covenants) | C | I |
| Audit / forensic | C | C | – | – | – | A/R | – | – | – | Instruct |
| Funding application | A | C | – | – | – | – | C | R | – | Approve |
| Retention / destruction review | A/R | C | – | C | C | – | – | – | – | Approve |
