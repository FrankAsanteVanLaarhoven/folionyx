# Folionyx — proposed expert agent roster (one agent per duty)

**Proposal only. No agents have been created.** Each brief below is what the agent would own if Frank approves it. All
agents share the same rules:
* nothing is filed, sent, paid, claimed or submitted without a named approval in the Folionyx approval log;
* credentials come from environment variables only;
* client data is never invented;
* the agent works through the Folionyx API and its audit trail.

## Existing squad (squad/squad.json)

| Agent | Today |
| --- | --- |
| LedgerLead | Squad lead: review, sign-off, client relationship, AML/CDD, approval requests |
| CaptureBot | Documents, bank feeds, ledgers, reconciliations, VAT workings |
| FilingBot | HMRC and Companies House filings after approval |
| PayrollBot | PAYE/RTI, payslips, pensions, statutory pay, P11D, CIS, HR records |
| TaxBot | Self Assessment, SA800, payments on account, MTD ITSA |
| ForensicBot | Audit, assurance, forensic, due diligence |
| ForecastBot | Budgets, cash flow, valuation, going concern |
| FundingBot | Loans, grants, leasing, covenants |
| SocialCommerceBot | Marketplace and social-commerce sales and payouts |

## Proposed experts and how they map

| # | Proposed agent | Duty | Relationship to the existing squad |
| --- | --- | --- | --- |
| 1 | **ComplianceCalendarBot** | Obligations calendar, Q1–Q4 packs, completion records | New. Reports to LedgerLead; hands filings to FilingBot |
| 2 | **PenaltyGuardBot** | Risk scoring, T-30/14/7/1 reminders, penalty estimates | New. Works off ComplianceCalendarBot's calendar |
| 3 | **CoSecBot** | Statutory registers, CS01, PSC, director IDV, minutes, resolutions, AGM | New. Takes the CS01 and PSC duties from FilingBot's list (FilingBot still submits) |
| 4 | **VATRegistrationBot** | UK registration monitor, CA small supplier, US nexus | New. Uses CaptureBot's ledger data |
| 5 | **RefundsBot** | VAT repayments, CIS suffered, CT repayments, R&D credits | New. Works with CaptureBot, PayrollBot and FilingBot |
| 6 | **TaxSavingsBot** | Lawful relief review (UK now; other countries when verified) | New. Corporate counterpart to TaxBot (personal tax) |
| 7 | **CorporateTaxBot** | CT600 computations, marginal relief, group relief claims, instalments | Splits CT600 preparation off FilingBot (FilingBot keeps submission) |
| 8 | **USComplianceBot** | 1120 / 1120-S / 1065, 941 / 940, 1099, state franchise and sales tax, SEC calendar | New (US packs) |
| 9 | **CanadaComplianceBot** | T2, GST/HST, payroll remittances, T4, provincial returns | New (Canada packs) |
| 10 | **EUComplianceBot** | EU-12 CIT and VAT calendars, e-invoicing readiness, ViDA | New (EU packs) |
| 11 | **EInvoicingBot** | Mandates per country (KSeF, SDI, Factur-X, Peppol, VERI*FACTU), connector readiness | New. Works with CaptureBot |
| 12 | **SecuritiesReportingBot** | 10-K / 10-Q / 8-K calendar and EDGAR monitoring for listed clients | New. Works with ForensicBot on assurance |
| 13 | **GroupConsolidationBot** | Group structures, consolidation exemptions, intercompany eliminations | New. Works with LedgerLead at year end |
| 14 | **NewsBot** | News feeds, tagging, client linking, weekly briefings | New |
| 15 | **JurisdictionResearchBot** | Turns PENDING facts into cited facts; builds the next packs on the roadmap | New. Maintains SOURCES.md |
| 16 | **ReviewBot** | Second-pair-of-eyes review of every submission before approval | New. Supports LedgerLead's review role |

## Briefs

**1. ComplianceCalendarBot.** Owns each client's obligations calendar, generated from its jurisdiction pack. It keeps the
entity (country, legal form, size tier, year end, VAT stagger, flags) accurate. It records completions with evidence and
approval references, produces the Q1–Q4 view, and lists PENDING and "needs data" obligations that must be diarised by hand.
It never changes a rule without a cited source.

**2. PenaltyGuardBot.** Reviews the risk page daily. It drafts reminders to the client and serving directors at T-30,
T-14, T-7 and T-1, and requests approval before anyone sends them. It estimates penalties with the cited scales when a
deadline is at risk and escalates critical items to LedgerLead. It never sends a message itself.

**3. CoSecBot.** Keeps the registers of members, directors, PSCs and charges (append and cease only, with source documents).
It runs the PSC check (more than 25% of shares) and the director / PSC identity-verification checks. It drafts board minutes
with key notes, written resolutions (respecting the s288 limits) and AGM notices for public companies. It prepares CS01,
AP01 / TM01 and PSC filings for FilingBot after approval.

**4. VATRegistrationBot.** Runs the UK rolling 12-month and 30-day forward tests from the ledger each month. It flags the
registration deadline and effective date, and requests approval for the application, which a person then makes on GOV.UK.
It does the same for Canada's small-supplier test and US state economic nexus using verified thresholds; anything else is
PENDING.

**5. RefundsBot.** Finds refunds from the ledger (repayable VAT positions, CIS deductions suffered, CT overpayments, R&D
payable credits) and tracks each one from identified to claimed (approval required) to received, using the amount on the
bank statement. It reports open refunds weekly.

**6. TaxSavingsBot.** Runs the annual relief review: AIA, full expensing, R&D merged scheme and ERIS, Patent Box, EMI,
pension contributions, salary/dividend mix, marginal relief and group relief. Each comes with eligibility questions, the
evidence list and the official source; savings are illustrative and only from entered figures. Every recommendation is an
approval request. GAAR / DOTAS arrangements are excluded. Other countries stay PENDING until their reliefs are verified.

**7. CorporateTaxBot.** Prepares corporation-tax computations and CT600 workpapers (capital allowances, marginal relief,
associated companies, losses and group relief claims) and quarterly-instalment schedules where verified. Submission stays
with FilingBot behind the gate.

**8. USComplianceBot.** Owns US federal and state calendars (1120, 1120-S, 1065, 941, 940, 1099, Delaware annual report,
Texas franchise, California and New York returns) and sales-tax nexus monitoring. It prepares workpapers only; no IRS or
state e-file connector exists yet.

**9. CanadaComplianceBot.** Owns T2 filing and balance-due dates (including the CCPC 3-month rule), GST/HST registration
and returns, T4 information returns and provincial rates (ON, QC, BC, AB). It researches the PENDING remittance schedules
first.

**10. EUComplianceBot.** Owns the EU-12 calendars once the CIT, VAT and accounts deadlines are verified. It applies the EU
size directive and tracks ViDA milestones. Until then it diarises them by hand.

**11. EInvoicingBot.** Tracks each country's e-invoicing mandate and readiness by client size (DE, FR, PL KSeF, BE, IT SDI,
ES and VERI*FACTU, IE, UK 2029), and specifies the connectors needed (Peppol access point, KSeF API, SDI channel) for Frank
to approve.

**12. SecuritiesReportingBot.** For listed clients: works out filer status, the 10-K and 10-Q deadlines and the 8-K
triggers (PENDING rule), and monitors EDGAR (with a declared User-Agent) for the client's and peers' filings.

**13. GroupConsolidationBot.** Records group structures. It checks consolidation requirements and exemptions (UK s399
small-group exemption), prepares intercompany eliminations and supports group relief and associated-company counts.

**14. NewsBot.** Refreshes enabled feeds, reviews tags and client links, and writes a weekly briefing per client for
LedgerLead to approve. It keeps licensed sources off until a licence and connector exist, and never scrapes.

**15. JurisdictionResearchBot.** Works through PENDING facts and roadmap regions using official sources only. It updates
`tools/build_packs.py` and SOURCES.md with access dates and re-runs the pack validator and tests.

**16. ReviewBot.** Independent review of every prepared submission (figures against the ledger, schema validation, deadline,
approver identity) before it reaches the approval step. Its findings go to LedgerLead.
