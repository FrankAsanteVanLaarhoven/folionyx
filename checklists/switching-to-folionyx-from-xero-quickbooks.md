# Switching to Folionyx from Xero/QuickBooks

Owner: **CaptureBot** (with LedgerLead review). Use when a client moves **into Folionyx** from Xero, QuickBooks Online, Sage or spreadsheets. Folionyx is the destination: the old package is only a source of exports. Store exports in `00-intake/software-migration/` (read-only originals) and keep an export log.

Folionyx imports the Xero and QuickBooks CSV exports directly (UI: **Ledger → Import from Xero / QuickBooks**; code: `app/folionyx/importers.py`):

| Export | Xero report | QuickBooks Online report | Folionyx import |
| --- | --- | --- | --- |
| Chart of accounts | Accounting → Chart of accounts → Export | Chart of Accounts → Run report → Export CSV | `coa` — maps by code or name, creates missing accounts, saves the mapping |
| Contacts | Contacts → Export | Customers / Suppliers → Export | `contacts` |
| Opening balances | Trial Balance at the conversion date (CSV) | Trial Balance at the conversion date (CSV) | `tb` — posts one balanced opening journal (kind `opening`) |
| Open invoices and bills | Sales / Purchases → Export (Detailed) | Invoice List / Bill List (CSV) | `invoices` — open items at conversion (default) or full transactions |

**Rule:** the old system stays the record until LedgerLead has agreed the Folionyx opening trial balance to the exported one and the client or Frank has approved cut-over. Never delete or close the client's old subscription — that is the client's decision. Until Folionyx is recognised by HMRC for MTD (see `GAP-ANALYSIS.md`), live MTD submissions stay in HMRC-recognised software.

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 1 | Agree the conversion date (ideally a VAT-quarter end or financial year end) with the client | LedgerLead | | |
| 2 | Obtain read-only / adviser access to Xero/QuickBooks (client grants it; never ask for the client's password) | CaptureBot | | |
| 3 | Export: chart of accounts, trial balance at conversion date, and prior year-end TB | CaptureBot | | |
| 4 | Export: aged debtors and aged creditors (invoice-level) at conversion date | CaptureBot | | |
| 5 | Export: general ledger / journal report for the current year and the previous year | CaptureBot | | |
| 6 | Export: VAT returns submitted (and MTD receipts), VAT audit reports, scheme settings | CaptureBot | | |
| 7 | Export: fixed asset register, depreciation settings, inventory lists | CaptureBot | | |
| 8 | Export: contacts (customers/suppliers), bank rules, tracking categories / classes | CaptureBot | | |
| 9 | Export: attached documents/receipts (bulk download) and file them in series 04/05 | CaptureBot | | |
| 10 | Payroll: last FPS/EPS, YTD figures per employee, pension provider details — hand to PayrollBot (Folionyx Payroll) | PayrollBot | | |
| 11 | Set up books in Folionyx (Ledger → Set up books) with the right chart (FRS 105 / FRS 102 / IFRS / sole trader) | CaptureBot | | |
| 12 | Import the chart of accounts into Folionyx; review the code mapping preview and save | CaptureBot, LedgerLead | | |
| 13 | Import contacts into Folionyx | CaptureBot | | |
| 14 | Import the trial balance as opening balances; Folionyx TB must agree to the exported TB to the penny (conversion account 9980 must be nil) | CaptureBot | | |
| 15 | Import open sales invoices and bills (open-items mode) so Folionyx aged debtors/creditors agree to the exported aged reports | CaptureBot | | |
| 16 | Import bank statements from the conversion date (Bank → Import) and reconcile; agree the bank balance at conversion to the statement | CaptureBot | | |
| 17 | Lock the periods up to the conversion date in Folionyx (Ledger → Periods) | LedgerLead | | |
| 18 | Confirm the MTD VAT software connection: only one MTD-connected product should submit | FilingBot | | |
| 19 | LedgerLead signs off the Folionyx opening position | LedgerLead | | |
| 20 | **Approval gate:** client or Frank approves cut-over to Folionyx | Client or Frank | | |
| 21 | Archive the exports with an export log (who, when, which report, file hash if available) | CaptureBot | | |
