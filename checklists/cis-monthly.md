# CIS monthly return checklist (contractors)

Owner: **PayrollBot** (with CaptureBot for the purchase ledger). Use one copy per tax month (6th to 5th) per contractor client. Store in `15-cis/<FY>/<MM>/`.

**Approval gate:** the CIS300 return is not filed and no deduction is paid until the **client or Frank** approves.

Key rules (GOV.UK, see SOURCES 27–29): monthly return due by the **19th** after the tax month end; nil return or inactivity request if no payments; deductions paid with PAYE by the **22nd** (19th by post). Deduction rates: **20%** registered (net payment status), **30%** unregistered, **0%** gross payment status. Late-return penalties start at £100. Wrong employment-status declarations can attract a penalty of up to £3,000.

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| 1 | List all payments to subcontractors in the tax month with invoices (labour and materials split) | CaptureBot | | |
| 2 | Verify any new subcontractor with HMRC before first payment; record the verification reference and deduction rate | PayrollBot | | |
| 3 | Employment-status check: confirm each subcontractor is genuinely self-employed (record the basis) | PayrollBot, LedgerLead | | |
| 4 | Calculate deductions on the labour element only (materials excluded with evidence) | PayrollBot | | |
| 5 | Check VAT: apply the **domestic reverse charge** where both parties are VAT-registered, the service is within CIS and the customer is not an end user or intermediary supplier | CaptureBot | | |
| 6 | Draft the CIS300 and payment and deduction statements | PayrollBot | | |
| 7 | **Approval gate:** client or Frank approves return and payment | Client or Frank | | |
| 8 | File CIS300 by the 19th; issue statements to subcontractors within 14 days of the tax month end | PayrollBot | | |
| 9 | Store the acknowledgement; post the CIS deductions to the PAYE/CIS control account | PayrollBot, CaptureBot | | |
| 10 | **Subcontractor clients:** reconcile CIS deductions suffered to statements; for companies, offset via EPS; for sole traders, pass to TaxBot for the SA100 | PayrollBot, TaxBot | | |
