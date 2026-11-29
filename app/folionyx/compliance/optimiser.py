"""Lawful tax-savings optimiser (recommendations only).

Every relief here is a statutory relief published by the tax authority. Each carries eligibility checks, the evidence
needed and a citation key into folionyx/data/packs/_sources.json. Schemes caught by DOTAS / DASVOIT or the GAAR are out
of scope and are never suggested. Savings are illustrative and only computed from figures you enter or that are in
the ledger; nothing is guessed. A recommendation becomes an approval request ("Tax saving recommendation") - it is
advice for a qualified person to review, not an action.
"""
from decimal import Decimal

from .. import ct as _ct

EXCLUDED = [
    {"id": "dotas", "name": "Arrangements notifiable under DOTAS / DASVOIT", "source": "uk_dotas"},
    {"id": "gaar", "name": "Abusive arrangements within the General Anti-Abuse Rule", "source": "uk_gaar"},
    {"id": "promoted", "name": "Marketed avoidance schemes, disguised remuneration and loan schemes", "source": "uk_dotas"},
]

# id, name, source, kind, eligibility questions (fact keys), evidence, notes
UK = [
    {"id": "aia", "name": "Annual Investment Allowance", "source": "SOURCES#37", "applies_to": ["company", "individual", "partnership"],
     "checks": [("plant_machinery_spend", "Qualifying plant and machinery bought in the period (not cars)", "amount"),
                ("aia_shared_group", "Is the AIA shared with companies under common control?", "bool")],
     "evidence": ["Purchase invoices and dates", "Fixed asset register", "Group / common-control allocation of the £1m limit"],
     "limit": 1000000, "deduction_rate": "1.00",
     "note": "£1,000,000 a year, pro-rated for short or long periods; one AIA for companies under common control."},
    {"id": "full_expensing", "name": "Full expensing (100% FYA) / 50% special rate FYA", "source": "uk_capital_allowances", "applies_to": ["company"],
     "checks": [("new_unused_main_pool_spend", "New and unused main-pool plant bought on or after 1 April 2023 (not cars)", "amount"),
                ("new_unused_special_rate_spend", "New and unused special-rate assets bought on or after 1 April 2023", "amount")],
     "evidence": ["Invoices showing new and unused assets", "Contract dates (on or after 1 April 2023)", "Asset classification"],
     "note": "Companies only; cars excluded; balancing charges apply on disposal."},
    {"id": "rd_merged", "name": "R&D: merged scheme (RDEC 20%)", "source": "uk_rd_merged", "applies_to": ["company"],
     "checks": [("rd_qualifying_spend", "Qualifying R&D expenditure (periods beginning on or after 1 April 2024)", "amount"),
                ("rd_advance_in_science", "Does the project seek an advance in science or technology?", "bool"),
                ("rd_claim_notification", "Claim notification made within 6 months of period end (if required)?", "bool")],
     "evidence": ["Project technical narrative", "Staff time records", "Subcontractor and EPW contracts", "Additional information form"],
     "credit_rate": "0.20",
     "note": "Above-the-line taxable credit; the net benefit depends on the company's tax position."},
    {"id": "eris", "name": "R&D: enhanced R&D intensive support (ERIS)", "source": "uk_rd_merged", "applies_to": ["company"],
     "checks": [("loss_making", "Loss-making in the period?", "bool"),
                ("rd_intensity_pct", "Relevant R&D expenditure as % of total relevant expenditure (30% condition)", "percent")],
     "evidence": ["Intensity calculation", "Loss computation", "Project narrative"],
     "note": "186% total deduction and payable credit up to 14.5% of the surrenderable loss for R&D-intensive loss-makers."},
    {"id": "patent_box", "name": "Patent Box (10% rate on qualifying IP profits)", "source": "uk_patent_box", "applies_to": ["company"],
     "checks": [("qualifying_patent", "Owns or exclusively licenses a qualifying patent (UK/EPO or listed)?", "bool"),
                ("patent_profits", "Relevant IP profits (from the streaming / nexus computation)", "amount")],
     "evidence": ["Patent grant", "Development condition evidence", "Nexus fraction computation", "Election"],
     "note": "Election needed within 2 years of the period end."},
    {"id": "emi", "name": "Enterprise Management Incentives (EMI) share options", "source": "uk_emi", "applies_to": ["company"],
     "checks": [("gross_assets", "Gross assets (limit £120m)", "amount"), ("employees", "Full-time equivalent employees (fewer than 500)", "number"),
                ("qualifying_trade", "Carries on a qualifying trade (not an excluded activity)?", "bool")],
     "evidence": ["Valuation agreed with HMRC (optional)", "Option agreements", "Notification to HMRC within the deadline"],
     "note": "Up to £250,000 per employee over 3 years; limits were £30m / 250 for options granted on or before 5 April 2026."},
    {"id": "pension_contrib", "name": "Employer pension contributions", "source": "uk_pension_aa", "applies_to": ["company"],
     "checks": [("director_pension_headroom", "Director's unused annual allowance (£60,000 standard; tapering may apply)", "amount")],
     "evidence": ["Scheme statements", "Board minute", "Wholly and exclusively justification"],
     "note": "Deductible for CT when paid; within the annual allowance there is no employee tax or NIC."},
    {"id": "salary_dividend", "name": "Director salary / dividend mix", "source": "SOURCES#50", "applies_to": ["company"],
     "checks": [("owner_managed", "Owner-managed company with director-shareholders?", "bool"),
                ("distributable_reserves", "Distributable reserves available for dividends", "amount")],
     "evidence": ["Management accounts showing reserves", "Board minutes and dividend vouchers", "Payroll records"],
     "note": "Compare using the Folionyx payroll (NIC thresholds, SOURCES#63) and CT engines; dividend tax rates are not yet held in Folionyx (PENDING)."},
    {"id": "marginal_relief", "name": "Marginal relief / associated companies review", "source": "SOURCES#50", "applies_to": ["company"],
     "checks": [("associated_companies", "Number of associated companies", "number")],
     "evidence": ["Group structure chart", "Control analysis (CTA 2010 s25)"],
     "note": "Limits £50,000 / £250,000 divided by 1 + associated companies; fraction 3/200."},
    {"id": "group_relief", "name": "Group relief for losses", "source": "uk_group_relief", "applies_to": ["company"],
     "checks": [("group_75pct", "75% group relationship with the loss-making company?", "bool"),
                ("group_losses_available", "Losses available for surrender", "amount")],
     "evidence": ["Group ownership evidence", "Surrender and claim notices", "Overlapping period computation"],
     "note": "Part 5 CTA 2010; claims and consents are made in the CT600s."},
]

PENDING_COUNTRIES = {
    "US": "Federal and state credits (e.g. research credit, bonus depreciation) not yet verified - PENDING.",
    "CA": "SR&ED, CCA accelerated rates and the small business deduction review not yet verified - PENDING.",
    "EU": "Member-state reliefs (patent boxes, R&D credits, super-deductions) not yet verified - PENDING.",
}


def _fy_tax(profit, fy, associates=0):
    if profit <= 0:
        return 0.0
    tax, _, _ = _ct.tax_for_fy(profit, profit, 365, associates, fy)
    return tax


def illustrative_ct_saving(profit, extra_deduction, fy, associates=0):
    """CT saved by an extra deduction on a 12-month period wholly in one FY. Estimate only."""
    before = _fy_tax(profit, fy, associates)
    after = _fy_tax(max(profit - extra_deduction, 0), fy, associates)
    return round(before - after, 2)


def review(entity, facts, fy=None):
    """facts: answers keyed by the check ids, plus optional 'taxable_profit' (GBP). Returns candidate reliefs."""
    if entity.get("country") != "GB":
        key = entity.get("country") if entity.get("country") in PENDING_COUNTRIES else "EU"
        return {"country": entity.get("country"), "status": "PENDING", "candidates": [], "note": PENDING_COUNTRIES[key], "excluded": EXCLUDED}
    kind = entity.get("kind") or "company"
    profit = facts.get("taxable_profit")
    assoc = int(facts.get("associated_companies") or 0)
    fy = fy or 2026
    out = []
    for r in UK:
        if kind not in r["applies_to"]:
            continue
        answers = {k: facts.get(k) for k, _, _ in r["checks"]}
        missing = [q for k, q, _ in r["checks"] if facts.get(k) is None]
        elig, why = _eligible(r["id"], answers, facts)
        saving = None
        if elig and profit is not None:
            ded = _deduction(r, answers)
            if ded:
                saving = illustrative_ct_saving(float(profit), ded, fy, assoc)
        out.append({"id": r["id"], "name": r["name"], "source": r["source"], "eligibility": elig, "reason": why,
                    "questions": [{"key": k, "question": q, "type": t, "answer": facts.get(k)} for k, q, t in r["checks"]],
                    "missing": missing, "evidence_required": r["evidence"], "note": r["note"],
                    "illustrative_ct_saving_gbp": saving,
                    "saving_basis": ("CT on taxable profit of %s before and after the deduction, FY%d rates (ct.RATES), %d associated companies" % (profit, fy, assoc)) if saving is not None else None})
    order = {"likely": 0, "needs information": 1, "not eligible": 2}
    out.sort(key=lambda x: (order[x["eligibility"]], -(x["illustrative_ct_saving_gbp"] or 0)))
    return {"country": "GB", "fy": fy, "candidates": out, "excluded": EXCLUDED,
            "disclaimer": "Recommendations only. Each needs review and approval by a qualified person before anything is claimed or filed."}


def _deduction(r, a):
    if r["id"] == "aia" and a.get("plant_machinery_spend"):
        return min(float(a["plant_machinery_spend"]), r["limit"])
    if r["id"] == "full_expensing":
        return float(a.get("new_unused_main_pool_spend") or 0) + 0.5 * float(a.get("new_unused_special_rate_spend") or 0) or None
    if r["id"] == "pension_contrib" and a.get("director_pension_headroom"):
        return float(a["director_pension_headroom"])
    return None


def _eligible(rid, a, facts):
    def need(*keys):
        return any(a.get(k) is None for k in keys)
    if rid == "aia":
        if need("plant_machinery_spend"):
            return "needs information", "Enter qualifying plant and machinery spend"
        return ("likely", "Qualifying spend entered") if float(a["plant_machinery_spend"]) > 0 else ("not eligible", "No qualifying spend")
    if rid == "full_expensing":
        tot = float(a.get("new_unused_main_pool_spend") or 0) + float(a.get("new_unused_special_rate_spend") or 0)
        if a.get("new_unused_main_pool_spend") is None and a.get("new_unused_special_rate_spend") is None:
            return "needs information", "Enter new and unused asset spend"
        return ("likely", "New and unused spend entered (consider against AIA - the same spend cannot be claimed twice)") if tot > 0 else ("not eligible", "No new and unused spend")
    if rid == "rd_merged":
        if need("rd_qualifying_spend", "rd_advance_in_science"):
            return "needs information", "Answer the R&D questions"
        if not a["rd_advance_in_science"] or float(a["rd_qualifying_spend"]) <= 0:
            return "not eligible", "No qualifying R&D"
        if a.get("rd_claim_notification") is False:
            return "not eligible", "Claim notification not made where required"
        return "likely", "RDEC is 20%% of qualifying spend = £%s (taxable credit)" % (Decimal(str(a["rd_qualifying_spend"])) * Decimal("0.20")).quantize(Decimal("0.01"))
    if rid == "eris":
        if need("loss_making", "rd_intensity_pct"):
            return "needs information", "Answer loss and intensity"
        return ("likely", "Loss-making and intensity at least 30%") if a["loss_making"] and float(a["rd_intensity_pct"]) >= 30 else ("not eligible", "Needs a loss and 30% intensity")
    if rid == "patent_box":
        if need("qualifying_patent"):
            return "needs information", "Confirm qualifying patent"
        return ("likely", "Qualifying patent held") if a["qualifying_patent"] else ("not eligible", "No qualifying patent")
    if rid == "emi":
        if need("gross_assets", "employees", "qualifying_trade"):
            return "needs information", "Enter gross assets, employees and trade test"
        ok = float(a["gross_assets"]) <= 120000000 and int(a["employees"]) < 500 and a["qualifying_trade"]
        return ("likely", "Within the limits for options granted after 5 April 2026") if ok else ("not eligible", "Outside the EMI limits or excluded trade")
    if rid == "pension_contrib":
        if need("director_pension_headroom"):
            return "needs information", "Enter the unused annual allowance"
        return ("likely", "Annual allowance headroom available") if float(a["director_pension_headroom"]) > 0 else ("not eligible", "No headroom")
    if rid == "salary_dividend":
        if need("owner_managed"):
            return "needs information", "Confirm owner-managed"
        return ("likely", "Review the mix each year") if a["owner_managed"] else ("not eligible", "Not owner-managed")
    if rid == "marginal_relief":
        p = facts.get("taxable_profit")
        if p is None:
            return "needs information", "Enter taxable profit"
        div = 1 + int(facts.get("associated_companies") or 0)
        return ("likely", "Profit is between the limits - timing of deductions matters") if 50000 / div < float(p) < 250000 / div else ("not eligible", "Profit is outside the marginal band")
    if rid == "group_relief":
        if need("group_75pct"):
            return "needs information", "Confirm 75% group"
        return ("likely", "75% group - review losses") if a["group_75pct"] and float(a.get("group_losses_available") or 0) > 0 else ("not eligible", "No 75% group or no losses")
    return "needs information", ""


def recommend(led, entity, relief_id, facts, who, fy=None):
    """Turn one candidate into an approval request. Never claims anything."""
    import json
    from .. import approvals
    res = review(entity, facts, fy)
    cand = next((c for c in res["candidates"] if c["id"] == relief_id), None)
    if not cand:
        raise ValueError("Unknown relief for this client")
    if cand["eligibility"] != "likely":
        raise ValueError("Answer the eligibility questions first (%s)" % cand["reason"])
    payload = {"relief": cand, "facts": facts, "entity": {k: entity.get(k) for k in ("country", "legal_form", "size_tier")}, "excluded": res["excluded"],
               "disclaimer": res["disclaimer"]}
    return approvals.request(led, "Tax saving recommendation", "Recommendation: %s" % cand["name"], json.dumps(payload, indent=2, default=str), who,
                             amount=int(round((cand["illustrative_ct_saving_gbp"] or 0) * 100)) or None)
