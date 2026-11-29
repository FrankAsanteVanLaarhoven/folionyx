# Payroll run checklist (per pay date)

Owner: **PayrollBot**. Use one copy per client per pay date. Store the completed copy in `06-payroll/<FY>/<MM>/`. Do not invent pay, hours, tax codes or NI numbers: every figure comes from client timesheets, contracts, HMRC notices or the payroll software.

**Approval gate (mandatory):** no net pay is released, no FPS/EPS is submitted, and no pension contribution file is uploaded until the **client or Frank** has approved the run, unless a standing written approval for on-or-before-payday RTI is on the permanent file (`01-permanent/`). PayrollBot never makes a payment itself.

| Field | Value |
| --- | --- |
| Client | *[from intake — do not invent]* |
| PAYE scheme reference | *[from `01-permanent/tax-references/PAYE-references.md`]* |
| Pay frequency (weekly / fortnightly / four-weekly / monthly) | |
| Tax period (month or week number) | |
| Pay date | |
| Payroll software used | |
| Prepared by (PayrollBot) | |
| LedgerLead review date | |
| Client or Frank approval (date, person, method) | |

## Reference rates for tax year 2026 to 2027 (6 April 2026 to 5 April 2027)

Confirm against HMRC *Rates and thresholds for employers 2026 to 2027* before each run; HMRC updates that page during the year. Source numbers refer to [../SOURCES.md](../SOURCES.md).

| Item | 2026/27 figure | Source |
| --- | --- | --- |
| Personal allowance / tax code | £12,570 a year; standard code 1257L; emergency 1257L W1/M1/X | 22 |
| Class 1 primary threshold | £242 a week / £1,048 a month / £12,570 a year | 22 |
| Secondary threshold (employer NIC starts) | £96 a week / £417 a month / £5,000 a year | 22 |
| Upper earnings limit | £967 a week / £4,189 a month / £50,270 a year | 22 |
| Employee NIC (category A) | 8% PT to UEL, 2% above UEL | 22 |
| Employer NIC (category A) | 15% above the secondary threshold; Class 1A and 1B also 15% | 22 |
| Employment Allowance | £10,500 a year (eligible employers) | 22 |
| National Living Wage (21+) from 1 April 2026 | £12.71 an hour; 18–20 £10.85; under 18 and apprentice £8.00 | 23 |
| NLW / NMW from 1 April 2027 (announced) | 21+ £13.21; 18–20 £11.27; under 18 and apprentice £8.31 | 23 |
| Statutory Sick Pay | £123.25 a week or 80% of average weekly earnings, whichever is lower; payable from the first day of sickness | 22 |
| SMP / SPP / SAP / ShPP / SPBP / SNCP | £194.32 a week or 90% of AWE if lower (SMP and SAP: 90% of AWE for the first 6 weeks) | 22 |
| Statutory payments recovery | 92%, or 109% if previous-year Class 1 NIC was £45,000 or less (SSP not recoverable) | 22 |
| Auto-enrolment earnings trigger | £10,000 a year (£833 a month) | 24 |
| Qualifying earnings band | £6,240 to £50,270 a year (£520 to £4,189 a month) | 24 |
| Apprenticeship Levy | 0.5% of pay bill over £3m; £15,000 allowance | 22 |

## A. Inputs (before calculating)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| A1 | Collect hours, overtime, commission, bonuses, deductions and expenses from the client; file the source in `06-payroll/<FY>/<MM>/` | PayrollBot | | |
| A2 | Process starters using [../templates/payroll-starter-form.md](../templates/payroll-starter-form.md): P45 or HMRC starter checklist, right-to-work evidence, contract, bank details stored outside file names | PayrollBot | | |
| A3 | Process leavers using [../templates/payroll-leaver-form.md](../templates/payroll-leaver-form.md): final pay, accrued holiday, P45 | PayrollBot | | |
| A4 | Apply any new HMRC coding notices (P6/P9), student or postgraduate loan start/stop notices, and attachment of earnings orders | PayrollBot | | |
| A5 | Record absence: sickness (SSP), family leave (SMP/SPP/SAP/ShPP/SPBP/SNCP), unpaid leave; keep the evidence the statutory scheme requires | PayrollBot | | |
| A6 | Salary-sacrifice and benefits changes agreed in writing by the client | PayrollBot | | |

## B. Calculate and check

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| B1 | Run the payroll in the software; export the payslips, payroll summary and gross-to-net report | PayrollBot | | |
| B2 | **Minimum-wage check:** pay for time worked ÷ hours ≥ the rate for each worker's age band (see table). Record the check | PayrollBot | | |
| B3 | Variance review against the previous period (headcount, gross, tax, NIC, pension); explain each material change | PayrollBot | | |
| B4 | Auto-enrolment: assess each worker against the trigger and qualifying earnings; enrol eligible jobholders; process opt-in/opt-out notices within the statutory windows | PayrollBot | | |
| B5 | Directors: confirm the NIC method (annual or alternative) is the one agreed for each director | PayrollBot | | |
| B6 | LedgerLead reviews the payroll summary and variance notes | LedgerLead | | |

## C. Approval gate

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| C1 | Send the payroll summary, net pay list and pension schedule to the client or Frank | LedgerLead | | |
| C2 | Record written approval (or standing approval reference). **No approval → stop** | Client or Frank | | |

## D. After approval

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| D1 | Submit the FPS **on or before the pay date**; store the acknowledgement | PayrollBot | | |
| D2 | Issue payslips to employees through the agreed secure channel (never by unencrypted email attachment with NI number visible) | PayrollBot | | |
| D3 | Client (or authorised payment operator) releases net pay; PayrollBot never initiates payments | Client or Frank | | |
| D4 | Upload pension contributions file to the provider by the provider's deadline | PayrollBot | | |
| D5 | EPS by the 19th of the following tax month if reclaiming statutory pay, claiming Employment Allowance, or reporting no payments | PayrollBot | | |
| D6 | PAYE/NIC (and any CIS deductions) payable to HMRC by the **22nd** of the next tax month (19th if by post); quarterly payers by the 22nd after the quarter | Client or Frank | | |
| D7 | Post the payroll journal (gross, employer NIC, pension, net pay, PAYE control) with paths to the report pack | PayrollBot, CaptureBot | | |

## E. Tax-year end (runs once, for the last pay date before 5 April)

| Step | Task | Owner | Evidence / path | Status |
| --- | --- | --- | --- | --- |
| E1 | Final FPS marked as final for the year (on or before payday) | PayrollBot | | |
| E2 | P60 to every employee employed at 5 April, by **31 May** | PayrollBot | | |
| E3 | P11D and P11D(b) (or payrolled benefits) by **6 July**; Class 1A paid by **22 July** (19 July by post) | PayrollBot | | |
| E4 | Update software for the new tax year rates and codes from 6 April | PayrollBot | | |

PayrollBot sign-off: ______________ date: ______  Client or Frank approval: ______________ date: ______
