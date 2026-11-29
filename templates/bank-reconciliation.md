# Bank reconciliation (template)

One per bank, card or payment-service account per month. Store in `02-books/<FY>/<MM>/trial-balance-and-workings/`. LedgerLead signs every reconciliation (month-end step C2).

| Field | Value |
| --- | --- |
| Client | |
| Account (name; last 4 digits only) | |
| Ledger code | 1200 / 1201 / … |
| Period end | |
| Statement path | `03-bank-statements/<FY>/<MM>/<file>` |

| Line | Item | Amount (£) | Evidence |
| --- | --- | --- | --- |
| 1 | Balance per bank statement at period end | | statement |
| 2 | Add: lodgements not yet credited (list below) | | |
| 3 | Less: payments not yet presented (list below) | | |
| 4 | **Adjusted bank balance (1 + 2 − 3)** | | |
| 5 | Balance per ledger at period end | | TB |
| 6 | **Difference (4 − 5) — must be nil** | | |

## Reconciling items

| Date | Description | Reference | Type (lodgement / unpresented) | Amount (£) | Cleared on (date) |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

Items older than 3 months are investigated and explained.

Prepared by (CaptureBot): ________ date: ____  Reviewed and signed (LedgerLead): ________ date: ____
