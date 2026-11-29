# Folionyx app

Local, zero-dependency browser UI and accounting engine.

```bash
cd Folionyx                      # or ledgerlead
python3 app/server.py --open     # http://localhost:8080, opens your browser
python3 app/server.py --port 9000
python3 -m unittest discover -s app/tests -t app/tests   # 89 tests (2 skipped unless FOLIONYX_ARELLE is set)
```

- `server.py` — Python 3.8+ standard-library HTTP server. Binds to 127.0.0.1 only; refuses other Host headers and cross-origin POSTs; every POST needs the header `X-Folionyx: 1` and `"confirm": true`. Bodies up to 64 KB (8 MB for statement and import uploads).
- `folionyx/` — the engine: `ledger.py` (double-entry books in `archive/<client>/ledger/books.sqlite`, immutable lines, hash-chained journals, periods), `reports.py`, `importers.py` (Xero / QuickBooks), `bank.py` (CSV / OFX / QFX / CAMT.053, rules, reconciliation), `openbanking.py` (disabled stubs), `payroll.py` (rates by tax year: 2026/27 and 2027/28 with a status per value), `hmrc/` (OAuth PKCE, fraud headers, VAT / ITSA / RTI, `ct600.py` CT600 v1.994 with CT2024 computations, `cis.py` CIS300 / verification / deduction statements, `p11d.py` P11D and P11D(b) on EXB 2025-26 and 2026-27), `companies_house.py` (accounts, CS01 with changes or the confirmation-and-verification statement, AD01, PSC01, PSC07, PSC verification statement, identity-verification checks), `ixbrl.py` (FRC 2026 taxonomy), `ct.py`, `approvals.py` (approval gate), `demo.py` (DEMO (example data) client), `api.py` (routes).
- `static/` — `index.html`, `app.js` (router, files, checklists), `engine.js` (Ledger, Invoices, Bank, Reports, VAT/MTD, Payroll incl. CIS, P11D and Rates by tax year, Filings incl. CT600, CS01, AD01 and PSC, Approvals), `styles.css`. No CDN, no inline scripts, no tracking.
- `tests/` — unit and flow tests with fixtures; HMRC and Companies House calls go to a `MockTransport`, never the network.
- `tools/ctcomp_import.py` — imports an HMRC CT computational taxonomy zip into `data/ctcomp/` (CT2024 is bundled; CT2025 is needed for periods ending after 31 March 2026).
- `data/` — FRC 2026 concept list, CT600 v1.994 schemas, CT2024 concepts, HMRC RTI 2026-27, CIS v1-2 and EXB schemas, Companies House XML gateway schemas, and (created on first HMRC use) `device-id.txt` for the fraud-prevention device ID — removed before packaging.

API (local only): `GET /api/info`, `/api/squad`, `/api/tree`, `/api/file?path=…`, `/api/checklists`, `/api/clients`, `/api/engine/status`, `/api/c/<client>/…` (books, accounts, journals, invoices, bank, reports, VAT, payroll, approvals, iXBRL); `POST /api/clients`, `/api/demo`, `/api/c/<client>/…`. Preparation routes: `ct600/prepare`, `ch/cs01`, `ch/ad01`, `ch/psc01`, `ch/psc07`, `ch/pscverify`, `cis/cis300`, `cis/verify`, `cis/statements`, `p11d/prepare`, `payroll/rates`, `payroll/calc`, `payroll/override/request`. Submission routes (`hmrc/vat/submit`, `hmrc/itsa/submit`, `rti/submit`, `ct600/submit`, `ch/submit`, `cis/submit`, `p11d/submit`) refuse unless the exact payload has an unused approval from a named person; `payroll/run` with PENDING 2027/28 rates needs an approved `override_ref`. RTI FPS/EPS and EXB for 2027-28 are blocked until HMRC's 2027-28 schemas are loaded.

Environment variables (never put credentials in files): see the main [README](../README.md) and [GAP-ANALYSIS.md](../GAP-ANALYSIS.md) §4.

Checklist ticks are stored in the browser's localStorage (per checklist, client and period); the markdown files are never modified by ticking.
