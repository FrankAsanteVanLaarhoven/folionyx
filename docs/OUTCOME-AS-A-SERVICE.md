# Folionyx — outcome-as-a-service catalogue (phase 13)

The practice sells **outcomes**, not hours. Each outcome has a measurable service level. The evidence for that service
level comes from Folionyx's own records: the approval log (`approvals` table plus `approvals/approval-log.csv`), the
hash-chained audit trail (`audit_log`), obligation completion records (`obligation_status`), the reminder outbox and the
refunds tracker. Prices below are **pricing models only**. No fee figures are proposed here; Frank sets them.

| # | Outcome | Service level (target) | Evidence in Folionyx | Pricing options | Agent |
| --- | --- | --- | --- | --- | --- |
| 1 | Every filing on time | 100% of calculated obligations filed by the due date; draft ready by T-14 | `obligation_status.late = 0`; approval `decided_at` and `executed_at` before `due`; risk page | Fixed monthly fee per entity, by size tier; service credit per late filing caused by the practice | ComplianceCalendarBot + FilingBot |
| 2 | Zero avoidable penalties | No penalty from late filing or late payment where the client supplied the data by the agreed cut-off | Penalty estimator log; late flags; reminder outbox status (T-30/14/7/1) | Included in 1; penalty-indemnity add-on (capped) | PenaltyGuardBot |
| 3 | Accurate submissions | No HMRC / Companies House rejections; no amendments for practice errors | Submission responses stored with the approval (`result_path`); audit trail | Included; re-work at no charge | FilingBot + ReviewBot |
| 4 | Refunds recovered | Every ledger-identified refund claimed within 30 days of identification | `refunds` table: `created_at` → `claimed_on` → `received_on`, with approval reference | Fixed fee per claim, or a share of the refund received (only where the professional body's rules allow) | RefundsBot |
| 5 | VAT / sales-tax registration on time | Registration requirement flagged in the month it arises (UK rolling 12-month test from the ledger); application approved before the deadline | VAT registration monitor output; "VAT registration application" approval timestamps | Per registration; monitoring included in 1 | VATRegistrationBot |
| 6 | Confirmation statements and register changes | CS01 filed within 14 days of the review date; register changes and PSC filings within the statutory windows | Registers (append and cease only) with audit; CS01 / PSC approvals | Annual company secretarial fee per entity | CoSecBot |
| 7 | Director and PSC identity compliance | Every serving director and PSC verified (or scheduled) before the deadline | `cosec_directors.idv_status` / `cosec_psc.idv_status`; checks page | Per person verified | CoSecBot |
| 8 | Board minutes and key notes | Minutes or written resolutions within 5 working days of the meeting; retained for 10 years | Files in `company-secretary/`; audit entries | Per meeting, or a cosec bundle | CoSecBot |
| 9 | Quarterly (Q1–Q4) compliance pack | Q1–Q4 filings and updates (VAT, PAYE, 10-Q, MTD ITSA updates) listed and completed per quarter | Q1–Q4 view; completion records | Quarterly fee | ComplianceCalendarBot |
| 10 | Lawful tax savings | Annual relief review for every company client; each recommendation cited and approved before use | "Tax saving recommendation" approvals with eligibility, evidence list and source | Fixed review fee; no contingent fees on avoidance; GAAR / DOTAS schemes excluded | TaxSavingsBot |
| 11 | Payroll accuracy | Payroll run and RTI FPS on or before payday | Pay runs, FPS approvals | Per employee per month | PayrollBot |
| 12 | Regulatory awareness | Material news for the client's jurisdictions linked to the client weekly | News items linked to clients | Included | NewsBot |

## How service-level evidence is produced

1. **Calendar** (`/compliance/calendar`): each obligation instance has a key `<obligation>:<period end>` and a due date
   from the pack rule.
2. **Completion** (`/compliance/mark`): records who, when, the evidence, and the approval reference when filed through
   Folionyx. `late = 1` if done after the due date.
3. **Approvals**: requested, decided (name, role, method, timestamp) and executed (submission reference). Each is single use.
4. **Audit trail**: every state change, including entity changes, register entries, reminders and refunds.
5. **SLA report (to build)**: on-time rate = completions with `late = 0` ÷ calculated obligations due in the period, for
   each client and outcome. The data is there; the report page is on the roadmap.

## What is not promised

* Countries with DATA-level packs: calendar dates only where the rule is verified. PENDING obligations are listed as
  "not calculated" and need manual diarising.
* No outcome depends on live submission until HMRC recognition and Companies House presenter credentials are in place.
* Penalty estimates follow the published scales. Interest, appeals and special cases are not modelled.
