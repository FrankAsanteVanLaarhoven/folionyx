# Folionyx — LedgerLead practice suite

**Folionyx** is the squad's accounting software: a double-entry ledger engine with invoicing, bank reconciliation, payroll, HMRC MTD / RTI and Companies House filing and iXBRL accounts, plus this pack of UK practice templates, checklists, charts of accounts, client archive and deadlines, all operated from a local browser UI (`app/`). Squad lead: **LedgerLead**. (Name checked by web search only on 28 November 2026: no existing accounting product found under it. **No trade-mark register search has been done** — search the UK IPO register and EUIPO/WIPO before relying on the name commercially.)

Build status: all 11 engine phases complete and tested (89 tests) — see [PROGRESS.md](PROGRESS.md). Phases 8–11 added CT600 with tagged CT computations, confirmation statements with changes plus AD01 / PSC forms and identity-verification checks, CIS300 / CIS verification / deduction statements, P11D and P11D(b), and payroll rates by tax year (2027/28 with a status on every value). Live HMRC / Companies House submission still needs the registrations in [GAP-ANALYSIS.md](GAP-ANALYSIS.md) §4; until then it runs against HMRC's sandbox and Companies House's test gateway.

## Run the UI

```bash
cd ~/Downloads/Folionyx        # wherever you unzipped it (folder Folionyx or ledgerlead)
python3 app/server.py --open   # opens http://localhost:8080 in your browser
```

Options: `python3 app/server.py --open` opens the browser for you; `--port 9000` uses another port (if 8080 is busy it moves to the next free port and prints the URL). Stop with **Ctrl+C**. On a Mac you can also double-click `start-mac.command` (first time: right-click → Open). No install needed: Python 3.8+ standard library only. Optional extras (`pip3 install -r requirements-optional.txt`): lxml for HMRC/Companies House XSD validation and IRmark canonicalisation, Arelle for deep iXBRL validation (`export FOLIONYX_ARELLE=$(which arelleCmdLine)`). It listens on 127.0.0.1 only. If `localhost` does not load, use `http://127.0.0.1:8080`.

UI pages: Dashboard · Clients · **Books:** Ledger · Invoices · Bank · Reports · **Tax & filing:** VAT/MTD · Payroll · Filings (Companies House + iXBRL) · Approvals · **Compliance:** Jurisdiction · Obligations & risk · Company secretary · Refunds · VAT registration · Tax savings · News · **Practice:** Checklists · Deadlines · Chart of accounts · Files · Squad & RACI. **Payroll → Rates by tax year** shows every 2026/27 and 2027/28 value with its status (CONFIRMED, ANNOUNCED, PROPOSED, DERIVED, STATUTORY or PENDING) and a warning banner. 2026/27 values are never reused for 2027/28: a live 2027/28 run with PENDING items is blocked unless an approver signs off an override that supplies the values. Until HMRC recognises Folionyx, check each client's payroll against HMRC's free Basic PAYE Tools before running it live. Click **Create DEMO** to make the separate client "DEMO (example data)" — every record in it is labelled EXAMPLE. Run the tests with `python3 -m unittest discover -s app/tests -t app/tests`.

Environment variables (credentials are never stored in files): `HMRC_CLIENT_ID`, `HMRC_CLIENT_SECRET` (sandbox by default; production also needs `HMRC_ENV=production` and `HMRC_ALLOW_PRODUCTION=1`), `HMRC_RTI_SENDER_ID`, `HMRC_RTI_PASSWORD`, `HMRC_VENDOR_ID` (RTI, and also used for CIS300, CIS verification and P11D), `HMRC_CT_SENDER_ID`, `HMRC_CT_PASSWORD` (CT600; External Test Service by default, `HMRC_CT_TEST_IN_LIVE=1` for Test-in-Live, still never a live submission without approval), `CH_API_KEY`, `CH_PRESENTER_ID`, `CH_PRESENTER_AUTH`, `CH_AUTH_CODE_<COMPANYNUMBER>` (live: `CH_ENV=live`, `CH_ALLOW_LIVE=1`), Open Banking `TRUELAYER_*` / `YAPILY_*` with `FOLIONYX_OPENBANKING=1`. News: `FOLIONYX_NEWS_AUTO_REFRESH_MINUTES` (background refresh, minimum 15), `SEC_USER_AGENT` (your organisation name and contact email; EDGAR stays off without it), opt-ins `FOLIONYX_NEWS_ENABLE_YAHOO=1` / `FOLIONYX_NEWS_ENABLE_FT_RSS=1` after reviewing their terms, and licence keys such as `FT_LICENCE_KEY` / `BLOOMBERG_LICENCE_KEY` (a key alone does not switch a source on; see [docs/NEWS-LICENSING.md](docs/NEWS-LICENSING.md)). Every submission needs a named approver in **Approvals** first; nothing is ever auto-submitted. See [GAP-ANALYSIS.md](GAP-ANALYSIS.md) for what Folionyx covers versus Xero/QuickBooks and what is still on the roadmap.

No real client data exists yet; the only sample data is the DEMO client. Do not invent figures, tax references, company numbers, or balances. Any illustration of a format or naming pattern is labelled **EXAMPLE**.

Checked against official UK sources on 28 November 2026 (Europe/London). Sources are listed in [SOURCES.md](SOURCES.md). Re-check GOV.UK, legislation.gov.uk, the FRC and Companies House before relying on a deadline, fee or rate that may have changed.

## Global compliance (phases 13–16)

Clients now carry a **jurisdiction**: country (UK full pack; US federal + DE/CA/NY/TX; Canada + ON/QC/BC/AB; the 12 largest EU economies as data packs), state or province, legal form, size tier (micro / small / medium / large / listed, or worked out from the figures), group role and year end. Set it when creating the client or on **Jurisdiction**. From it Folionyx builds:
* the obligations calendar, with Q1–Q4, risk scores, penalty estimates and draft reminders at T-30/14/7/1 (drafts only; approval before anyone sends them);
* company secretary registers and checks;
* refunds tracking, the VAT / sales-tax registration monitor and the lawful tax-savings review (recommendations need approval);
* a News page fed by official sources.

Unverified rules are PENDING and are never calculated. See [docs/ARCHITECTURE-GLOBAL.md](docs/ARCHITECTURE-GLOBAL.md), [docs/OUTCOME-AS-A-SERVICE.md](docs/OUTCOME-AS-A-SERVICE.md), [docs/AGENT-ROSTER.md](docs/AGENT-ROSTER.md) (proposal only) and [docs/NEWS-LICENSING.md](docs/NEWS-LICENSING.md).

## Sign-in and two-factor authentication

Optional local accounts with authenticator-app two-factor sign-in (TOTP), recovery codes and a policy (on by default) requiring two-factor sign-in for anyone who can approve or submit HMRC / Companies House filings. This fills HMRC's `Gov-Client-Multi-Factor` fraud-prevention header. Set it up under **Account & security**; see [docs/SECURITY-MFA.md](docs/SECURITY-MFA.md).

## How to use

1. Create the client folder: in the UI use **Clients → New client** (or copy `archive/_client-template/` for a company, `archive/_individual-template/` for a Self Assessment individual). Then run [checklists/client-onboarding.md](checklists/client-onboarding.md).
2. Choose the matching chart of accounts in `chart-of-accounts/` from the framework agreed at intake (FRS 105, FRS 102, IFRS, or sole trader / partnership).
3. Run close procedures from `checklists/` (month-end, year-end, VAT, payroll, CIS, Self Assessment, migration).
4. Complete `templates/client-intake.md` (or `individual-intake.md`) and the AML/CDD record first; use `templates/status-report.md` and `management-accounts-pack.md` for recurring reporting.
5. Nothing is filed, sent, paid or submitted until the **client or Frank** has approved (see the approval gate in the checklists) — record every approval in `templates/approval-log.csv`.

## Index

| Path | What it is |
| --- | --- |
| [archive/README.md](archive/README.md) | Client archive layout, how to instantiate a client, and links to retention and naming rules |
| [archive/RETENTION-POLICY.md](archive/RETENTION-POLICY.md) | UK record-retention policy (Companies Act 2006, HMRC, VAT OSS/MOSS, PAYE, NMW, pensions, and related rules) |
| [archive/FILE-NAMING-AND-TRACEABILITY.md](archive/FILE-NAMING-AND-TRACEABILITY.md) | File-naming convention and the source-document traceability rule |
| [archive/_client-template/](archive/_client-template/) | Empty folder tree for one client business (`00-intake` … `99-correspondence`) |
| [chart-of-accounts/README.md](chart-of-accounts/README.md) | UK numbering scheme, VAT defaults, and statement-line conventions |
| [chart-of-accounts/frs-102-small-medium.csv](chart-of-accounts/frs-102-small-medium.csv) | FRS 102 chart for small and medium companies (Companies Act Format 1) |
| [chart-of-accounts/frs-105-micro-entity.csv](chart-of-accounts/frs-105-micro-entity.csv) | FRS 105 micro-entity chart (SI 2008/409 Section C formats) |
| [chart-of-accounts/ifrs.csv](chart-of-accounts/ifrs.csv) | IFRS / UK-adopted IAS variant (IAS 1 minimum lines, plus common UK operational accounts) |
| [checklists/month-end-close.md](checklists/month-end-close.md) | Ordered month-end close checklist with specialist owners and the approval gate |
| [checklists/year-end-close.md](checklists/year-end-close.md) | Ordered year-end close checklist, including CT600, accounts, CS01 and payment deadlines |
| [templates/client-intake.md](templates/client-intake.md) | Client intake questionnaire |
| [templates/status-report.md](templates/status-report.md) | Recurring status report template |
| [SOURCES.md](SOURCES.md) | Official sources consulted, with URLs and access date |
| [GAP-ANALYSIS.md](GAP-ANALYSIS.md) | What a full practice suite needs vs what Folionyx has; what was added; roadmap |
| [archive/_individual-template/](archive/_individual-template/README.md) | Archive tree for Self Assessment individuals (TaxBot) |
| [chart-of-accounts/sole-trader-partnership.csv](chart-of-accounts/sole-trader-partnership.csv) | Sole trader / partnership chart mapped to SA103F, SA105, SA800 |
| [checklists/payroll-run.md](checklists/payroll-run.md) | Payroll run per pay date with 2026/27 rates (PayrollBot) |
| [checklists/cis-monthly.md](checklists/cis-monthly.md) | CIS300 monthly return (PayrollBot) |
| [checklists/vat-return.md](checklists/vat-return.md) | VAT return under MTD, schemes, DRC, box workings |
| [checklists/self-assessment.md](checklists/self-assessment.md) | SA100 / SA800, payments on account, MTD for Income Tax (TaxBot) |
| [checklists/client-onboarding.md](checklists/client-onboarding.md) | End-to-end client take-on |
| [checklists/switching-to-folionyx-from-xero-quickbooks.md](checklists/switching-to-folionyx-from-xero-quickbooks.md) | Switching to Folionyx from Xero/QuickBooks — imports CoA, contacts, opening TB and open invoices into Folionyx |
| [templates/](templates/) | Engagement letter, AML/CDD, starter/leaver, bank rec, fixed asset register, depreciation policy, accruals/prepayments, aged debtors/creditors, management accounts, approval log, individual intake |
| [deadlines/](deadlines/README.md) | Compliance calendar Nov 2026 – Apr 2028 and recurring / client-relative rules |
| [policies/DATA-PROTECTION-AND-ACCESS.md](policies/DATA-PROTECTION-AND-ACCESS.md) | UK GDPR policy and squad access matrix |
| [squad/ROLES-AND-RACI.md](squad/ROLES-AND-RACI.md) | Roles and RACI for all nine agents (`squad.json` feeds the UI) |
| [app/](app/README.md) | Folionyx browser UI and engine (`app/folionyx/`), tests in `app/tests/` |
| [PROGRESS.md](PROGRESS.md) | Engine build phases and test status |
| [requirements-optional.txt](requirements-optional.txt) | Optional extras: lxml, Arelle |
| `app/tools/ctcomp_import.py` | Imports an HMRC CT computational taxonomy zip (e.g. CT2025, when HMRC publishes a download) into `app/folionyx/data/ctcomp/` |

## Squad roles (owners in the checklists)

| Role | Responsibility in this pack |
| --- | --- |
| CaptureBot | Data entry, bookkeeping, bank and document capture |
| FilingBot | HMRC and Companies House filings and submissions (only after approval) |
| ForensicBot | Audit, assurance and forensic review |
| ForecastBot | Forecasts, budgets and valuations |
| FundingBot | Funding applications, facilities and covenant monitoring |
| SocialCommerceBot | Marketplace / platform / social-commerce sales and payouts |
| PayrollBot | Payroll and HR: PAYE/RTI, payslips, auto-enrolment, statutory pay, P45/P60/P11D, CIS, starters/leavers, HR records |
| TaxBot | Self Assessment (SA100, SA800), payments on account, MTD for Income Tax quarterly updates |
| LedgerLead | Technical review and sign-off of the close |
| Client or Frank | **Approval gate** — required before anything is filed, sent, paid or submitted |

## Key policy decisions

- **Retention default for companies:** keep records for **6 years from the end of the accounting period** they relate to (HMRC / Company Tax Return rule). This is longer than the Companies Act 2006 minimum for private companies (3 years from the date records are made) and is the working rule for this archive. Longer periods apply in stated cases (VAT OSS/MOSS 10 years, capital assets, open enquiries, National Minimum Wage, automatic enrolment, and others). See [archive/RETENTION-POLICY.md](archive/RETENTION-POLICY.md).
- **Micro-entity formats are not “abridged accounts”.** FRS 105 uses the statutory micro-entity formats in Section C of Schedule 1 to SI 2008/409. “Abridged” is a separate small-company option. See [chart-of-accounts/README.md](chart-of-accounts/README.md).
- **Traceability:** every ledger entry must link to a source-document path in the client archive.
- **No invented identifiers or figures** in templates or examples.

## What this pack does not do

- It does not contain any live client, bank, payroll or tax data (the DEMO client is EXAMPLE data only).
- It does not yet submit live to HMRC or Companies House — that needs HMRC recognition / production credentials, an RTI vendor ID and Companies House software-filer approval (GAP-ANALYSIS §4).
- It is not legal, tax or audit advice. Deadlines, fees and rates must be confirmed against current official guidance for the entity in question (including first-year, public-company, large-company instalment and VAT-scheme variants).
