"""Regenerate the phase 13-16 section of SOURCES.md from folionyx/data/packs/_sources.json (run after build_packs.py)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
START, END = "<!-- packs:start -->", "<!-- packs:end -->"

UNVERIFIED = [
    "Every PENDING fact in the packs (value and due date null): see `/api/packs/<code>` → `pending`, and the coverage table in docs/ARCHITECTURE-GLOBAL.md.",
    "EU-12 CIT return, VAT return and annual-accounts deadlines, and local GAAP framework citations, are PENDING for all 12 member states.",
    "US: Form 8-K four-business-day rule (SEC form PDF returned 403), New York corporate rates, California Form 100 due date and state sales-tax rate, Delaware LLC tax, LLC / sole-proprietor federal treatment - PENDING.",
    "Canada: GST/HST filing periods, payroll remittance schedules, the federal business-limit citation, ASPE / IFRS citation, Quebec CO-17 and Alberta AT1 return dates - PENDING. Quebec small-business rate 2.2% is ANNOUNCED.",
    "France 3.3% social contribution on corporate tax - not on the cited page, PENDING.",
    "UK: VAT stagger-to-quarter mapping and the CT payment 'day after 9 months' month-end convention are DERIVED from the cited rules; Marginal Relief fraction 3/200 uses SOURCE 50; bank holidays are not modelled (UK and EU due dates are not moved).",
    "Weekend roll for US and Canadian due dates follows the cited agency rule (next business day); federal and provincial holidays are not modelled.",
    "News: IMF reuse terms (the www.imf.org RSS returned 403 from the build machine; the IMF Media Center RSS is used), European Commission and EUR-Lex reuse terms, Yahoo Finance and FT RSS terms for commercial use, and the SEC EDGAR endpoint URLs (403 without a declared User-Agent from the build machine) - PENDING. Licensed publishers (FT, Bloomberg, Law360, LexisNexis, Argus, Platts, Gulf News, Nikkei, SCMP): no licence terms were read; summaries in docs/NEWS-LICENSING.md are descriptive, not verified.",
    "Risk score bands are Folionyx's own heuristic, not an official measure. Penalty estimates cover the published scales only (no interest, appeals or special cases).",
    "Tax-savings optimiser: dividend tax rates are not held (salary/dividend comparison PENDING); reliefs for countries other than the UK are PENDING.",
    "Companies Act 2006 sections quoted in the company secretary templates (s154, s168, s177, s182, s282, s283, s288, s297, s30, s307, s324, s337, s510) are cited to the Act's contents page (uk_ca2006_registers); individual section pages were not each re-read.",
]


def render():
    s = json.load(open(os.path.join(ROOT, "app", "folionyx", "data", "packs", "_sources.json")))
    new = sorted((v for v in s.values() if v.get("how") != "existing SOURCES.md entry"), key=lambda v: v["n"])
    lines = [START, "## Added 29 November 2026 — jurisdiction packs, compliance automation and news (phases 13–16)", "",
             "Generated from `app/folionyx/data/packs/_sources.json` by `app/tools/sources_md.py`. Pack facts cite these by key; earlier entries are reused as `SOURCES#n`. All accessed %s." % new[0]["accessed"], ""]
    keys = {v["n"]: k for k, v in s.items()}
    for v in new:
        lines.append("%d. %s — %s (key `%s`%s)" % (v["n"], v["title"], v["url"], keys[v["n"]], "" if v.get("how") in (None, "fetched") else "; " + v["how"]))
    lines += ["", "### Not independently verified in phases 13–16 (PENDING or DERIVED)", ""] + ["- " + u for u in UNVERIFIED] + ["", END]
    return "\n".join(lines)


def main():
    p = os.path.join(ROOT, "SOURCES.md")
    body = open(p, encoding="utf-8").read()
    block = render()
    if START in body:
        body = body[:body.index(START)] + block + body[body.index(END) + len(END):]
    else:
        body = body.rstrip() + "\n\n" + block + "\n"
    open(p, "w", encoding="utf-8").write(body)
    print("SOURCES.md updated: %d new sources" % block.count("(key `"))


if __name__ == "__main__":
    main()
