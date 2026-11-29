# Client archive

This folder is the records archive for LedgerLead engagements.

There is **no client data in this pack**. Start a new client by copying the `_client-template/` tree — do not invent a client folder or any identifiers in advance.

## Contents

| Path | Purpose |
| --- | --- |
| [RETENTION-POLICY.md](RETENTION-POLICY.md) | UK retention rules (working default: 6 years from the end of the accounting period; longer where VAT OSS/MOSS, capital assets, enquiries, NMW, pensions and other rules require it) |
| [FILE-NAMING-AND-TRACEABILITY.md](FILE-NAMING-AND-TRACEABILITY.md) | `YYYY-MM-DD_counterparty_doctype_amount-ref` naming, and the rule that every ledger entry links to a document path |
| [_client-template/](_client-template/) | Empty tree for one client business |

## How to open a client archive

1. Complete [../templates/client-intake.md](../templates/client-intake.md) with information supplied by the client or taken from official documents. Do not guess company numbers, UTRs, VAT numbers, or dates.
2. Copy `_client-template/` to a sibling folder named after the legal entity (for example the registered name, once known). Keep `_client-template/` itself empty of client data.
3. Rename each `_FY-TEMPLATE` folder to the client's financial year, using `FY-YYYY-YY` for a year that spans two calendar years, or `FY-YYYY` when the year end is 31 December.  
   **EXAMPLE** (fictional year-end only): a company with a 31 March 2027 year end would use `FY-2026-27`.
4. Drop source documents into the correct numbered series and month, named per the naming convention.
5. Record official tax and companies references only in `01-permanent/tax-references/`, copied from HMRC or Companies House documents — never invented.
6. Apply [RETENTION-POLICY.md](RETENTION-POLICY.md). Set the destruction-review date at each year-end close; do not delete anything without LedgerLead review and client or Frank approval.

## Numbered series (one client)

| Folder | Holds |
| --- | --- |
| `00-intake` | Completed intake, `aml-kyc/` CDD record, take-on notes, `software-migration/` export logs |
| `01-permanent` | Incorporation, engagement letter, official tax-reference notifications, accounting policies, authorised signatories |
| `02-books` | Period books: journals, trial balances and workings, by financial year and month |
| `03-bank-statements` | Bank, card and payment-service statements and feeds |
| `04-sales-invoices` | Sales invoices, credit notes and sales day-book exports |
| `05-purchase-invoices-receipts` | Supplier invoices, receipts and expense claims |
| `06-payroll` | RTI reports, payroll journals, pension and benefits packs; `hr-records/<employee-ref>/` per employee (PayrollBot) |
| `07-vat` | VAT workings, MTD submissions and acknowledgements |
| `08-corporation-tax` | CT computations, CT600, iXBRL tax packs, payment acknowledgements |
| `09-companies-house` | Filed accounts, confirmation statements and other registry filings |
| `10-year-end` | Statutory accounts packs, year-end journals, asset register, stock and cut-off, approvals |
| `11-audit-forensic` | Audit or forensic planning, testing evidence and reports (if instructed) |
| `12-forecasts-valuation` | Forecasts, budgets and valuation files |
| `13-funding` | Funding applications, facilities, covenants |
| `14-social-commerce` | Marketplace / platform reports and payout reconciliations |
| `15-cis` | Construction Industry Scheme returns, verifications and statements (only if the client is in CIS) |
| `99-correspondence` | Letters and emails with the client, HMRC, Companies House and others |

Live ledger data (Xero, QuickBooks or other) is not a substitute for this archive. Exports and source documents still land here, and every ledger entry must point at a path in this tree.

## Individuals (Self Assessment)

Individuals, sole traders, landlords and partnership members use [`_individual-template/`](_individual-template/README.md) instead (owner: TaxBot). A director usually has **both**: the company folder and a personal folder; link them in each intake.

## Creating a client from the browser

Run the Folionyx UI (`python3 app/server.py`) and use **Clients → New client**. It copies the chosen template to `archive/<client-slug>/` after you confirm, and never overwrites an existing folder.
