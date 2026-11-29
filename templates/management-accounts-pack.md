# Management accounts pack (template)

Monthly or quarterly. Prepared by **CaptureBot**, commentary by **LedgerLead**, forecast by **ForecastBot**, covenants by **FundingBot**. Store in `02-books/<FY>/<MM>/` and share with the client only after LedgerLead review. No figures are pre-filled.

## Contents

1. **Cover and headline KPIs** — revenue, gross margin %, EBITDA, net profit, cash, debtor days, creditor days, headcount.
2. **Profit and loss** — month, year to date, budget, variance, prior year.
3. **Balance sheet** — current month vs prior month and prior year end.
4. **Cash flow** — operating, investing, financing; 13-week cash forecast (ForecastBot).
5. **Aged debtors and creditors** — from [aged-debtors.csv](aged-debtors.csv) / [aged-creditors.csv](aged-creditors.csv).
6. **VAT, PAYE, CT and SA liabilities** — amounts and due dates (link to the compliance calendar).
7. **Covenant tests** (FundingBot) — headroom vs facility terms.
8. **Payroll summary** (PayrollBot) — headcount, gross pay, employer costs.
9. **Commentary** — top 5 variances explained, risks, actions.
10. **Open items** — DOC-MISSING list, approvals pending ([approval-log.csv](approval-log.csv)).

| KPI | Definition |
| --- | --- |
| Gross margin % | (Revenue − cost of sales) ÷ revenue |
| EBITDA | Operating profit + depreciation + amortisation |
| Debtor days | Trade debtors ÷ credit sales × days in period |
| Creditor days | Trade creditors ÷ credit purchases × days in period |
| Current ratio | Current assets ÷ current liabilities |
| Cash runway (months) | Cash ÷ average monthly net cash burn |
