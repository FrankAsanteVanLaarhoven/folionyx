# Client folder template

Copy this entire tree when a real client is taken on. Leave this template empty of client data.

Financial-year folders are named `_FY-TEMPLATE` on purpose. When instantiating a year, rename the copy to `FY-YYYY-YY` or `FY-YYYY` (see the archive README). Month folders `01`–`12` follow the calendar month, unless the client's year end requires a different convention — if so, record the convention in `01-permanent/accounting-policies/`.

Do not invent company numbers, UTRs, VAT numbers, bank account numbers, or balances anywhere in this tree.

## Tree

```
00-intake/
01-permanent/
  incorporation-docs/
  engagement-letter/
  tax-references/          ← official-source placeholders only; no real IDs in the template
  accounting-policies/
  authorised-signatories/
02-books/_FY-TEMPLATE/01–12/{journals,trial-balance-and-workings}/
03-bank-statements/_FY-TEMPLATE/01–12/
04-sales-invoices/_FY-TEMPLATE/01–12/
05-purchase-invoices-receipts/_FY-TEMPLATE/01–12/
06-payroll/_FY-TEMPLATE/01–12/
07-vat/_FY-TEMPLATE/{returns,workings}/
08-corporation-tax/_FY-TEMPLATE/{computations,ct600-and-ixbrl,correspondence-hmrc}/
09-companies-house/_FY-TEMPLATE/{accounts-filed,confirmation-statement,other-filings}/
10-year-end/_FY-TEMPLATE/{statutory-accounts,journals-and-accruals,fixed-asset-register,stock-and-cut-off,review-and-approvals}/
11-audit-forensic/_FY-TEMPLATE/{planning,testing-and-evidence,reports}/
12-forecasts-valuation/_FY-TEMPLATE/{forecasts,valuations}/
13-funding/_FY-TEMPLATE/{applications,facilities-and-covenants}/
14-social-commerce/_FY-TEMPLATE/{01–12,platform-reports}/
99-correspondence/_FY-TEMPLATE/{client,hmrc,companies-house,other}/
```

Naming and the source-document traceability rule: [../FILE-NAMING-AND-TRACEABILITY.md](../FILE-NAMING-AND-TRACEABILITY.md).  
Retention: [../RETENTION-POLICY.md](../RETENTION-POLICY.md).
