# File naming and source-document traceability

**Status:** template / working rule for every client archive.  
**No live client data.** Illustrations are labelled **EXAMPLE** and use fictional counterparties and amounts.

## 1. File-naming convention

Use this pattern for source documents (invoices, receipts, statements, payroll outputs, VAT workings, correspondence attachments):

```
YYYY-MM-DD_counterparty_doctype_amount-ref.ext
```

| Segment | Rule |
| --- | --- |
| `YYYY-MM-DD` | Document date (invoice date, statement period-end date, letter date, or tax-point date — be consistent and record which date was used if it is not obvious). Use ISO order only. |
| `counterparty` | Short legal or trading name of the other party (supplier, customer, bank, platform, HMRC, Companies House, employee surname-plus-initial only where a payroll artefact must be filed). Use PascalCase or hyphens; no spaces. Never put a National Insurance number, full bank account number, or other secret in the file name. |
| `doctype` | Controlled term from the list below. Use hyphens, not spaces. |
| `amount-ref` | Optional but preferred: a document reference, and/or a major-units amount **without a currency symbol**. Separate multiple tokens with hyphens. If the amount is included, it is the gross or the figure on the face of the document — and it is a label, not a substitute for the ledger. |
| `.ext` | Keep the original format where possible (`pdf`, `png`, `csv`, `ofx`, `xlsx`, etc.). Prefer PDF/A for scans of paper originals. |

If a segment is unknown, use `UNK` in that position rather than inventing a name, date, or reference. Replace `UNK` once the document is identified.

### 1.1 Doctype list (controlled terms)

`sales-invoice`, `sales-credit`, `purchase-invoice`, `purchase-credit`, `receipt`, `expense-claim`, `bank-statement`, `bank-payment-advice`, `platform-payout`, `platform-report`, `payroll-fps`, `payroll-eps`, `payslip-pack`, `p60-pack`, `p11d`, `pension-contribution`, `vat-return`, `vat-workings`, `mtd-submission-receipt`, `ct600`, `ct-computation`, `ct-payment-receipt`, `statutory-accounts`, `ixbrl`, `confirmation-statement`, `companies-house-filing`, `engagement-letter`, `incorporation`, `hmrc-letter`, `companies-house-letter`, `board-minute`, `stock-count`, `fixed-asset-invoice`, `loan-agreement`, `grant-award`, `correspondence`, `other`.

Add a new term only with LedgerLead agreement, and update this list.

### 1.2 Examples (fictional — EXAMPLE only)

These are **EXAMPLE** names for a fictional counterparty and fictional amounts. They are not client data.

- EXAMPLE: `2026-03-15_EXAMPLE-AcmeSuppliesLtd_purchase-invoice_1250-00-INV00421.pdf`
- EXAMPLE: `2026-03-31_EXAMPLE-ClearBank_bank-statement_Mar2026.pdf`
- EXAMPLE: `2026-04-07_EXAMPLE-ShopPlatform_platform-payout_PO-8891.csv`
- EXAMPLE: `2026-04-30_HMRC_vat-return_2026Q4-receipt.pdf`
- EXAMPLE: `2026-01-12_UNK_receipt_UNK.pdf` — unnamed till receipt, to be identified before posting.

### 1.3 Where the file lives

Put the file in the correct numbered folder for that client and period (see `_client-template/`). Do not rely on the file name alone to classify it.

- Sales documents → `04-sales-invoices/<FY>/<MM>/`
- Purchase documents and receipts → `05-purchase-invoices-receipts/<FY>/<MM>/`
- Bank statements → `03-bank-statements/<FY>/<MM>/`
- And so on, as described in the folder READMEs.

Permanent items (incorporation, engagement letter, official tax-reference notifications) live in `01-permanent/` and still follow the naming pattern, with `doctype` from the list above.

If a document belongs to more than one place (for example a fixed-asset invoice), store the **original** under the source-document folder (`05-…` or `01-permanent`) and place a pointer or a clearly marked copy in `10-year-end/…/fixed-asset-register/`. Do not create unlinked duplicates as the only copy.

## 2. Source-document traceability rule

**Every ledger entry must link to a document path.**

A posting is not complete until the bookkeeping record (journal line, invoice register, cash line, or payroll journal) contains a traceable pointer to the supporting file (or files) in the client archive.

### 2.1 What “link” means

Use one or more of the following, in this order of preference:

1. A structured **source-path** field on the journal or subledger line, using a path relative to the client root, for example (EXAMPLE only):  
   `05-purchase-invoices-receipts/FY-2025-26/03/2026-03-15_EXAMPLE-AcmeSuppliesLtd_purchase-invoice_1250-00-INV00421.pdf`
2. The same path recorded in the accounting system's attachment / source-document field, provided the file also exists in the archive path above (the accounting system is not the only copy).
3. For a bundle (for example a bank rec pack), the journal references the pack path, and the pack's cover sheet lists each constituent document path.

If software cannot store a path, record the path in the journal narrative **and** in the month-end working-paper index.

### 2.2 Completeness tests

- No “balancing” or suspense-clearing entry is left without a document path, except a same-day correction that itself references the original document and the correcting memo path.
- Accruals and prepayments reference the invoice, contract, or calculation working paper that supports them.
- Payroll journals reference the payroll report pack for that pay date.
- Depreciation journals reference the fixed-asset register path.
- VAT control movements reference the VAT working papers and, when filed, the MTD submission receipt.
- Platform or social-commerce payout journals reference both the payout advice and the underlying sales report.
- Opening balances on a new client reference the incoming trial balance and the agreed take-on working paper — never an undocumented round-sum.

### 2.3 Missing documents

If a posting must be made before the source file is available (for example a bank payment with the invoice still outstanding):

1. Post to the appropriate account, not to an undocumented “adjustment”.
2. Flag the line as `DOC-MISSING`.
3. File a dated **missing-document note** in `99-correspondence/` (or the period workings folder) explaining what is awaited and who is chasing it.
4. Clear the flag only when the document is in the archive and the path has been written back to the ledger line.

Month-end cannot be signed off by LedgerLead while material `DOC-MISSING` flags remain, unless the client or Frank has accepted the gap in writing on the close pack.

## 3. Related rules

- Retention: [RETENTION-POLICY.md](RETENTION-POLICY.md).
- Folder tree: [_client-template/README.md](_client-template/README.md).
- Do not put live Unique Taxpayer References, VAT numbers, or other official identifiers into this template pack. Record them only in the client's own `01-permanent/tax-references/` files, copied from an official source.
