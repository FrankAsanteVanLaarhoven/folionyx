# Chart of accounts templates

Three CSV templates for a UK company (or UK group company using IFRS). Choose one framework at intake and keep it consistent. **No balances or example amounts are included.**

| File | Use when |
| --- | --- |
| [frs-102-small-medium.csv](frs-102-small-medium.csv) | FRS 102, including small entities applying Section 1A and medium-sized companies |
| [frs-105-micro-entity.csv](frs-105-micro-entity.csv) | The micro-entities regime (FRS 105) |
| [ifrs.csv](ifrs.csv) | IFRS / UK-adopted IAS |

Columns in every file:

| Column | Content |
| --- | --- |
| `code` | 4-digit UK-style account code (see numbering below) |
| `name` | Account name |
| `type` | `fixed_asset` · `accumulated_depreciation` · `current_asset` · `current_liability` · `non_current_liability` · `provision` · `equity` · `income` · `expense` · `taxation` · `suspense` |
| `statement_line` | Statutory or IFRS line the account rolls up to (see conventions below) |
| `vat_default` | Default UK VAT treatment: `Standard 20%` · `Reduced 5%` · `Zero` · `Exempt` · `Outside scope` · `n/a` |
| `notes` | Mapping caveats, when not to use the account, and coding guidance |

`vat_default` is a starting point for bookkeeping, not a tax opinion. Code each supply from the invoice and from current GOV.UK VAT-rate guidance. Balance-sheet, equity, payroll-gross, depreciation, interest, tax and dividend accounts use `n/a` or `Outside scope` as appropriate.

Rates verified on 28 November 2026 from https://www.gov.uk/vat-rates: standard **20%**, reduced **5%**, zero **0%**, plus exempt supplies. “Outside scope” is not a VAT rate; it marks transactions that are outside UK VAT.

## Numbering scheme

A conventional UK 4-digit scheme (Sage-style ranges), used consistently across the three files so a client can move framework with a mapping rather than a full recode:

| Range | Meaning |
| --- | --- |
| 0xxx | Fixed assets (cost and accumulated depreciation / amortisation), including intangibles and fixed-asset investments |
| 1xxx | Current assets: stock, debtors, prepayments, bank and cash, current-asset investments |
| 2xxx | Liabilities: creditors, VAT, PAYE, accruals, borrowings, provisions (current and non-current) |
| 3xxx | Capital and reserves |
| 4xxx | Income (turnover split by VAT default, plus other operating income) |
| 5xxx | Cost of sales / direct costs |
| 6xxx | Operating expenses (staff, premises, office, motor, professional, marketing, and similar) |
| 7xxx | Depreciation, disposals, finance income and finance costs |
| 8xxx | Taxation and appropriations (including dividends) |
| 9xxx | Suspense and mispostings — must be cleared; never a dumping ground at close |

Add client-specific bank or income codes in a spare slot inside the same range (for example 1201, 1202 for extra bank accounts). Do not reuse a code that already has a meaning in the template.

## Statement-line conventions

### FRS 102 (small and medium)

`statement_line` follows **Companies Act Format 1** in the Large and Medium-sized Companies and Groups (Accounts and Reports) Regulations 2008 (SI 2008/410), Schedule 1, Part 1, Section B — which FRS 102 uses for individual accounts of companies that are not banks or insurers.

- Balance sheet: `BS F1` plus the statutory letter/numeral and heading, for example `BS F1 B.II.1 Land and buildings`.
- Profit and loss (function of expense): `PL F1` plus the line number and heading, for example `PL F1 1 Turnover`. Lines 15–18 were deleted by SI 2015/980.

Small companies may instead use the shorter-form (or, where still permitted, abridged or adapted) formats in the Small Companies and Groups (Accounts and Directors' Report) Regulations 2008 (SI 2008/409). The codes still roll up: small shorter-form balance sheets present assets as fixed or current at a higher level, so drop the Arabic-numeral detail if producing shorter-form accounts. An **abridged** small-company balance sheet (where still permitted) presents only the lettered and Roman-numeral headings. Member consent and current Companies House rules must be checked before abridged or filleted filing.

P&L Format 1 classifies expenses by function (cost of sales, distribution, administrative). Template expense accounts carry a **default** function in `statement_line`. Recode a line (for example factory depreciation to cost of sales, selling-staff costs to distribution) when that is the true function. Format 2 (by nature) is also permitted by SI 2008/410; this template is built for Format 1.

### FRS 105 (micro-entity) — these are not “abridged accounts”

FRS 105 requires the **micro-entity formats** in **Section C of Schedule 1** to SI 2008/409 (as amended, including by SI 2013/3008). FRS 105 paragraph 4.3 (2018 official text) requires a statement of financial position in accordance with one of those formats.

They are **not** the same thing as “abridged accounts”. Abridged formats are a small-company (typically FRS 102 Section 1A) option. This pack maps FRS 105 accounts to **Format 1**:

Balance sheet (Format 1) headings:

- Called up share capital not paid
- Fixed assets
- Current assets
- Prepayments and accrued income
- Creditors: amounts falling due within one year
- Net current assets / (liabilities) *(subtotal — not an account)*
- Total assets less current liabilities *(subtotal — not an account)*
- Creditors: amounts falling due after more than one year
- Provisions for liabilities
- Accruals and deferred income
- Capital and reserves

Income statement (the Section C profit-and-loss format; by nature):

- A Turnover
- B Other income
- C Cost of raw materials and consumables
- D Staff costs
- E Depreciation and other amounts written off assets
- F Other charges
- G Tax
- H Profit or loss *(subtotal — not an account)*

Format 2 (assets, then capital, reserves and liabilities) is also permitted; this template maps to Format 1. FRS 105 omits or simplifies several FRS 102 items (no deferred tax, no revaluation model, no capitalised development costs, no fair-value reserve). Those codes are simply not in the FRS 105 file.

### IFRS variant

`statement_line` uses IAS 1 minimum line items (paragraphs 54 and 82) as `SFP …` (statement of financial position) or `PL …` (profit or loss), plus a small number of widely used additional lines that IAS 1 permits (for example cost of sales, administrative expenses, other operating income). Current / non-current presentation is used.

This is a practical UK operating chart, not a full list of every IFRS 9 / IFRS 17 / IFRS 16 disclosure account. Insurance specialists and complex financial-instrument portfolios will need extra codes. UK-adopted IAS is the usual UK legal reference for companies required or choosing to use IFRS.

## How to use

1. Agree the framework at intake and record it in `01-permanent/accounting-policies/`.
2. Import the matching CSV into the bookkeeping system, or map the client's existing Xero/QuickBooks codes to these codes in a mapping sheet (do not invent opening balances).
3. Add bank and income analysis codes in unused slots in the same range.
4. Keep VAT defaults only as defaults; the invoice governs the rate.
5. Every posting still needs a source-document path (see the traceability rule).

## Sources

See [../SOURCES.md](../SOURCES.md), especially SI 2008/410 Schedule 1, SI 2008/409 Schedule 1 Section C, FRS 105 (FRC), IAS 1 paragraphs 54 and 82, and GOV.UK VAT rates.

## Sole trader / partnership chart (added 28 November 2026)

`sole-trader-partnership.csv` uses an `SA-` prefix so it cannot be confused with the company charts. Income and expense codes map to the SA103F and SA105 categories (which MTD for Income Tax quarterly updates also use); partners' current accounts feed the SA800 partnership statement. Drawings and capital are equity, never expenses. Category names are paraphrased - confirm against the current form year.
