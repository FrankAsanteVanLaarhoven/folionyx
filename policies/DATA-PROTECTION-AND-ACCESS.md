# Data protection, confidentiality and access policy

Applies to every client archive, the Folionyx UI and every squad agent. Legal basis: UK GDPR and the Data Protection Act 2018 (as amended, including by the Data (Use and Access) Act 2025 — see SOURCES; detailed changes not reviewed in this pack). The practice should be registered with the ICO and pay the data protection fee unless exempt.

## 1. Principles (UK GDPR Article 5)

Lawful, fair and transparent · purpose-limited · data-minimised · accurate · storage-limited (see [../archive/RETENTION-POLICY.md](../archive/RETENTION-POLICY.md)) · secure · accountable.

## 2. Roles

| Activity | Practice role (default — confirm per engagement) |
| --- | --- |
| Accounts, tax returns, advice | Controller (professional services) |
| Payroll bureau processing on the client's instructions | Processor — needs an Article 28 processing agreement in the engagement letter |
| AML / CDD records | Controller (legal obligation, MLR 2017) |

## 3. Access matrix

| Data | LedgerLead | CaptureBot | FilingBot | PayrollBot | TaxBot | ForensicBot | ForecastBot | FundingBot | SocialCommerceBot | Frank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Books, bank, invoices (02–05) | RW | RW | R | R | R | R | R | R | RW (14) | RW |
| Payroll (06) and HR records | R | – | R (RTI) | RW | R (directors) | R if instructed | – | – | – | RW |
| Special category HR data (health, etc.) | R | – | – | RW | – | – | – | – | – | RW |
| VAT / CT / Companies House (07–09) | RW | RW | RW | – | R | R | R | R | – | RW |
| Individual SA archives | R | – | R | R (P60/P11D) | RW | – | – | – | – | RW |
| AML / CDD (00-intake/aml-kyc) | RW | – | – | – | – | – | – | – | – | RW (MLRO) |

R = read, RW = read/write, – = no access.

## 4. Rules

1. Never put NI numbers, UTRs, bank account numbers, dates of birth or health information in **file or folder names**.
2. Never send personal data by unencrypted email attachment. Use the client portal or encrypted files with the password sent separately.
3. The Folionyx UI binds to `127.0.0.1` only — it is a local viewer and must not be exposed to a network or the internet.
4. Laptops and backups holding the archive are full-disk encrypted; backups are encrypted and access-logged.
5. Data subject requests (access, rectification, erasure) go to LedgerLead within 2 working days; respond within one month. Erasure is refused where a statutory retention period applies — record the reason.
6. Personal data breach: tell Frank immediately; assess and, where required, report to the ICO within **72 hours** of becoming aware; tell the client (and affected people where required).
7. Destruction: only after the retention period, with LedgerLead review and client or Frank approval; log what was destroyed and when.
8. Agents must not copy client data to services outside the approved stack.
