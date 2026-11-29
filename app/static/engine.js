/* Folionyx engine pages: Ledger, Invoices, Bank, Reports, VAT/MTD, Payroll, Filings, Approvals.
   Vanilla JS, no inline handlers (the server's CSP forbids them). Uses helpers exported by app.js. */
(function () {
  "use strict";
  var F = window.Folionyx;
  if (!F) return;
  var esc = F.esc, api = F.api, $main = F.main, routes = F.routes;
  var LS_CLIENT = "folionyx:client", LS_WHO = "folionyx:who";
  var VAT_CODES = ["S", "R", "Z", "E", "O", "RC", "PVA", "NIEU_S", "NIEU_P"];

  function slug() { return localStorage.getItem(LS_CLIENT) || ""; }
  function who() { return localStorage.getItem(LS_WHO) || ""; }
  function base() { return "/api/c/" + encodeURIComponent(slug()); }
  function get(p) { return api(base() + p); }
  function post(p, body) {
    body = Object.assign({ confirm: true, who: who() }, body || {});
    return api(p.indexOf("/api/") === 0 ? p : base() + p, {
      method: "POST", headers: { "Content-Type": "application/json", "X-Folionyx": "1" }, body: JSON.stringify(body)
    });
  }
  function money(p) {
    if (p === null || p === undefined || p === "") return "";
    var n = Number(p) / 100, s = Math.abs(n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return n < 0 ? "(" + s + ")" : s;
  }
  function pounds(v) { return Number(v || 0).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function today() { return F.iso(new Date()); }
  function $(s, root) { return (root || document).querySelector(s); }
  function $$(s, root) { return Array.prototype.slice.call((root || document).querySelectorAll(s)); }
  function val(id) { var e = document.getElementById(id); return e ? (e.type === "checkbox" ? e.checked : e.value.trim()) : ""; }
  function on(id, ev, fn) { var e = document.getElementById(id); if (e) e.addEventListener(ev, fn); }
  function msg(el, text, ok) { el = typeof el === "string" ? document.getElementById(el) : el; if (el) el.innerHTML = '<div class="' + (ok ? "okmsg" : "err") + '">' + esc(text) + "</div>"; }
  function fail(el) { return function (e) { msg(el, e.message, false); }; }
  function clientInfo() {
    return { screen: { width: screen.width, height: screen.height, scaling_factor: window.devicePixelRatio || 1, colour_depth: screen.colorDepth },
             window: { width: window.innerWidth, height: window.innerHeight } };
  }
  function field(id, label, input) { return '<div class="field"><label for="' + id + '">' + label + "</label>" + input + "</div>"; }
  function inp(id, value, type, extra) { return '<input id="' + id + '" type="' + (type || "text") + '" value="' + esc(value == null ? "" : value) + '"' + (extra || "") + ">"; }
  function sel(id, opts, value) { return '<select id="' + id + '">' + opts.map(function (o) { var v = typeof o === "string" ? o : o[0], l = typeof o === "string" ? o : o[1]; return '<option value="' + esc(v) + '"' + (String(v) === String(value) ? " selected" : "") + ">" + esc(l) + "</option>"; }).join("") + "</select>"; }
  var NUMH = /^(Debit|Credit|Amount|Balance|Net|VAT|Gross|Outstanding|Total|Current|1-30|31-60|61-90|90\+|Tax|NIC|Pay|Loans|Pension|Score|£)/;
  function table(head, rows, cls) { return '<table class="t ' + (cls || "") + '"><thead><tr>' + head.map(function (h) { return "<th" + (NUMH.test(h) ? ' class="n"' : "") + ">" + h + "</th>"; }).join("") + "</tr></thead><tbody>" + (rows.join("") || '<tr><td colspan="' + head.length + '" class="muted">Nothing yet.</td></tr>') + "</tbody></table>"; }
  function readFile(input) { return new Promise(function (res, rej) { var f = input && input.files && input.files[0]; if (!f) return rej(new Error("Choose a file first")); var r = new FileReader(); r.onload = function () { res({ name: f.name, text: r.result }); }; r.onerror = function () { rej(new Error("Could not read the file")); }; r.readAsText(f); }); }
  function tabs(names, current) { return '<div class="tabs">' + names.map(function (n) { return '<button data-tab="' + n[0] + '" class="' + (n[0] === current ? "on" : "") + '">' + n[1] + "</button>"; }).join("") + "</div>"; }
  function bindTabs(hashBase) { $$(".tabs button[data-tab]").forEach(function (b) { b.addEventListener("click", function () { location.hash = "#/" + hashBase + "/" + b.getAttribute("data-tab"); }); }); }
  function openModal(html) { F.modal.innerHTML = '<div class="box" style="width:min(860px,94vw);max-height:88vh;overflow:auto">' + html + '<div class="row"><button class="btn" id="m-close">Close</button></div></div>'; F.modal.classList.remove("hidden"); on("m-close", "click", F.closeModal); }
  function accountOptions(accts, filter) { return accts.filter(filter || function () { return true; }).map(function (a) { return [a.code, a.code + " " + a.name]; }); }
  function pre(o) { return '<pre class="code">' + esc(typeof o === "string" ? o : JSON.stringify(o, null, 2)) + "</pre>"; }

  // ---------- client bar (every engine page) ----------
  function shell(title, sub, needBooks) {
    return api("/api/clients").then(function (r) {
      var cl = r.clients;
      if (!slug() && cl.length) localStorage.setItem(LS_CLIENT, (cl.find(function (c) { return c.demo; }) || cl[0]).slug);
      if (slug() && !cl.some(function (c) { return c.slug === slug(); })) localStorage.setItem(LS_CLIENT, cl.length ? cl[0].slug : "");
      var cur = cl.find(function (c) { return c.slug === slug(); });
      var hasDemo = cl.some(function (c) { return c.slug === "demo-example-data"; });
      var bar = '<div class="clientbar"><strong>Client</strong>' + (cl.length ? sel("cb-client", cl.map(function (c) { return [c.slug, c.name]; }), slug()) : '<span class="muted">No clients yet</span>') +
        (cur && cur.demo ? '<span class="demo">EXAMPLE DATA</span>' : "") +
        '<span style="flex:1"></span><label class="muted" for="cb-who">Your name</label>' + inp("cb-who", who(), "text", ' placeholder="recorded in the audit trail" style="width:200px"') +
        (hasDemo ? "" : '<button class="btn" id="cb-demo">Create DEMO (example data)</button>') + "</div>";
      var head = "<h1>" + title + '</h1><p class="sub">' + sub + "</p>" + bar + '<div id="pg-msg"></div>';
      if (!cur) { $main.innerHTML = head + '<div class="card empty"><h2>No client selected</h2><p class="muted">Create a client on the <a href="#/clients">Clients</a> page, or create the DEMO client to try Folionyx with example data.</p></div>'; bindBar(); return null; }
      return get("/books").then(function (b) {
        $main.innerHTML = head + '<div id="pg"></div>';
        bindBar();
        if (needBooks && !b.initialised) { setupBooks(b); return null; }
        return b;
      });
    });
  }
  function bindBar() {
    on("cb-client", "change", function (e) { localStorage.setItem(LS_CLIENT, e.target.value); F.route(); });
    on("cb-who", "change", function (e) { localStorage.setItem(LS_WHO, e.target.value.trim()); });
    on("cb-demo", "click", function () { post("/api/demo", {}).then(function (r) { localStorage.setItem(LS_CLIENT, r.slug); F.route(); }).catch(fail("pg-msg")); });
  }
  function setupBooks(b) {
    var name = (b.client && b.client.name) || "";
    $("#pg").innerHTML = '<div class="card"><h2>Set up books</h2><p class="muted">Creates <span class="mono">archive/' + esc(slug()) + '/ledger/books.sqlite</span> with a chart of accounts and twelve monthly periods. Switching from Xero or QuickBooks? Set up here, then use Ledger → Import from Xero / QuickBooks.</p><div class="form-grid">' +
      field("s-coa", "Chart of accounts", sel("s-coa", [["frs102", "FRS 102 (small/medium company)"], ["frs105", "FRS 105 (micro-entity)"], ["ifrs", "IFRS"], ["sole", "Sole trader / partnership"]], "frs102")) +
      field("s-fy", "First day of financial year", inp("s-fy", new Date().getFullYear() + "-04-01", "date")) +
      field("s-name", "Legal name", inp("s-name", name)) + field("s-num", "Company number", inp("s-num", "")) +
      field("s-vrn", "VAT number (9 digits)", inp("s-vrn", "")) + field("s-paye", "Employer PAYE ref (123/AB456)", inp("s-paye", "")) +
      field("s-ao", "Accounts Office ref", inp("s-ao", "")) + field("s-dir", "Directors (comma separated)", inp("s-dir", "")) +
      '</div><div class="row"><button class="btn primary" id="s-go">Set up books</button></div><div id="s-msg"></div></div>';
    on("s-go", "click", function () {
      post("/init", { coa: val("s-coa"), fy_start: val("s-fy"), company: { company_name: val("s-name"), company_number: val("s-num"), vrn: val("s-vrn"), paye_ref: val("s-paye"), accounts_office_ref: val("s-ao"), directors: val("s-dir") } })
        .then(function () { F.route(); }).catch(fail("s-msg"));
    });
  }

  // ---------- Ledger ----------
  routes.ledger = function (seg) {
    var tab = seg[0] || "journals";
    return shell("Ledger", "Double-entry books: balanced journals only, immutable postings (correct by reversal), period locking, hash-chained audit trail.", true).then(function (b) {
      if (!b) return;
      $("#pg").innerHTML = tabs([["journals", "Journals"], ["new", "New journal"], ["accounts", "Accounts"], ["contacts", "Contacts"], ["periods", "Periods"], ["audit", "Audit trail"], ["import", "Import from Xero / QuickBooks"], ["settings", "Settings"]], tab) + '<div id="tab" class="section"></div>';
      bindTabs("ledger");
      var t = $("#tab");
      if (tab === "journals") return get("/journals?limit=300").then(function (js) {
        t.innerHTML = table(["No.", "Date", "Kind", "Memo", "Source document", "By", "Amount", ""], js.map(function (j) {
          return "<tr><td>" + esc(j.number) + "</td><td>" + esc(j.date) + "</td><td>" + esc(j.kind) + (j.reverses_id ? ' <span class="pill warn">reversal</span>' : "") + "</td><td>" + esc(j.memo) + '</td><td class="mono">' + esc(j.source_document) + "</td><td>" + esc(j.created_by) + '</td><td class="n">' + money(j.total) + '</td><td><button class="btn" data-j="' + j.id + '">View</button></td></tr>';
        }));
        $$("button[data-j]").forEach(function (bt) { bt.addEventListener("click", function () { showJournal(bt.getAttribute("data-j")); }); });
      });
      if (tab === "new") return get("/accounts").then(function (accts) { journalForm(t, accts); });
      if (tab === "accounts") return Promise.all([get("/accounts"), get("/reports/tb?as_of=" + today())]).then(function (r) {
        var bal = {}; r[1].rows.forEach(function (x) { bal[x.code] = x.debit - x.credit; });
        t.innerHTML = '<div class="card"><h3>Add account</h3><div class="form-grid">' + field("a-code", "Code", inp("a-code", "")) + field("a-name", "Name", inp("a-name", "")) +
          field("a-type", "Type", sel("a-type", ["income", "expense", "current_asset", "fixed_asset", "accumulated_depreciation", "current_liability", "non_current_liability", "equity", "provision"], "expense")) +
          field("a-line", "Statement line (e.g. PL F1 5 Administrative expenses)", inp("a-line", "")) + '</div><div class="row"><button class="btn primary" id="a-go">Add</button></div><div id="a-msg"></div></div><div class="section">' +
          table(["Code", "Name", "Type", "Statement line", "VAT default", "Balance"], r[0].map(function (a) { return "<tr><td>" + esc(a.code) + "</td><td>" + esc(a.name) + (a.is_bank ? ' <span class="pill">bank</span>' : "") + (a.is_control ? ' <span class="pill">control</span>' : "") + "</td><td>" + esc(a.type) + '</td><td class="muted">' + esc(a.statement_line) + "</td><td>" + esc(a.vat_default) + '</td><td class="n">' + money(bal[a.code] || 0) + "</td></tr>"; })) + "</div>";
        on("a-go", "click", function () { post("/accounts", { code: val("a-code"), name: val("a-name"), type: val("a-type"), statement_line: val("a-line") }).then(function () { F.route(); }).catch(fail("a-msg")); });
      });
      if (tab === "contacts") return get("/contacts").then(function (cs) {
        t.innerHTML = '<div class="card"><h3>Add contact</h3><div class="form-grid">' + field("c-name", "Name", inp("c-name", "")) + field("c-kind", "Type", sel("c-kind", ["customer", "supplier", "both"], "customer")) +
          field("c-email", "Email", inp("c-email", "")) + field("c-vat", "VAT number", inp("c-vat", "")) + '</div><div class="row"><button class="btn primary" id="c-go">Add</button></div><div id="c-msg"></div></div><div class="section">' +
          table(["Name", "Type", "Email", "VAT number", "Source"], cs.map(function (c) { return "<tr><td>" + esc(c.name) + "</td><td>" + esc(c.kind) + "</td><td>" + esc(c.email) + "</td><td>" + esc(c.vat_number) + '</td><td class="mono">' + esc(c.source_document) + "</td></tr>"; })) + "</div>";
        on("c-go", "click", function () { post("/contacts", { name: val("c-name"), kind: val("c-kind"), email: val("c-email"), vat_number: val("c-vat") }).then(function () { F.route(); }).catch(fail("c-msg")); });
      });
      if (tab === "periods") return get("/periods").then(function (ps) {
        t.innerHTML = '<div class="toolbar"><button class="btn" id="p-year">Add next financial year</button></div><div id="p-msg"></div>' +
          table(["Start", "End", "Status", "Locked by", ""], ps.map(function (p) { return "<tr><td>" + esc(p.start) + "</td><td>" + esc(p.end) + '</td><td><span class="pill ' + (p.status === "locked" ? "bad" : "ok") + '">' + esc(p.status) + "</span></td><td>" + esc(p.locked_by || "") + "</td><td>" + (p.status === "locked" ? '<button class="btn" data-unlock="' + p.id + '">Re-open…</button>' : '<button class="btn" data-lock="' + p.id + '">Lock (and earlier)</button>') + "</td></tr>"; }));
        on("p-year", "click", function () { post("/year/add", {}).then(function () { F.route(); }).catch(fail("p-msg")); });
        $$("button[data-lock]").forEach(function (bt) { bt.addEventListener("click", function () { post("/periods/lock", { period_id: bt.getAttribute("data-lock") }).then(function () { F.route(); }).catch(fail("p-msg")); }); });
        $$("button[data-unlock]").forEach(function (bt) { bt.addEventListener("click", function () { var r = prompt("Reason for re-opening this period (recorded in the audit trail):"); if (r) post("/periods/unlock", { period_id: bt.getAttribute("data-unlock"), reason: r }).then(function () { F.route(); }).catch(fail("p-msg")); }); });
      });
      if (tab === "audit") return Promise.all([get("/audit?limit=300"), get("/verify")]).then(function (r) {
        t.innerHTML = '<div class="' + (r[1].ok ? "okmsg" : "err") + '">Journal hash chain: ' + (r[1].ok ? "intact" : esc(JSON.stringify(r[1]))) + "</div>" +
          table(["When", "Who", "Action", "Entity", "Detail"], r[0].map(function (a) { return "<tr><td>" + esc(a.at) + "</td><td>" + esc(a.who) + "</td><td>" + esc(a.action) + "</td><td>" + esc(a.entity) + " " + esc(a.entity_id || "") + '</td><td class="mono" style="font-size:11px">' + esc(a.detail) + "</td></tr>"; }));
      });
      if (tab === "import") return importPage(t);
      if (tab === "settings") {
        var s = b.settings || {};
        var keys = [["company_name", "Legal name"], ["company_number", "Company number"], ["vrn", "VAT number"], ["utr", "UTR"], ["nino", "NINO (sole trader ITSA)"], ["itsa_business_id", "ITSA business ID"], ["paye_ref", "Employer PAYE ref"], ["accounts_office_ref", "Accounts Office ref"], ["directors", "Directors (comma separated)"], ["principal_activity", "Principal activity"], ["vat_scheme", "VAT scheme"]];
        t.innerHTML = '<div class="card"><div class="form-grid">' + keys.map(function (k) { return field("st-" + k[0], k[1], inp("st-" + k[0], s[k[0]] || "")); }).join("") + '</div><div class="row"><button class="btn primary" id="st-go">Save</button></div><div id="st-msg"></div></div>';
        on("st-go", "click", function () { var v = {}; keys.forEach(function (k) { v[k[0]] = val("st-" + k[0]); }); post("/settings", { values: v }).then(function () { msg("st-msg", "Saved", true); }).catch(fail("st-msg")); });
      }
    });
  };
  function showJournal(id) {
    get("/journal/" + id).then(function (j) {
      openModal("<h2>Journal " + esc(j.number) + '</h2><p class="muted">' + esc(j.date) + " · " + esc(j.memo) + ' · source <span class="mono">' + esc(j.source_document) + "</span> · by " + esc(j.created_by) + " · hash " + esc((j.hash || "").slice(0, 16)) + "…</p>" +
        table(["Account", "Description", "VAT", "Debit", "Credit"], (j.lines || []).map(function (l) { return "<tr><td>" + esc(l.account_code) + " " + esc(l.account_name || "") + "</td><td>" + esc(l.description || "") + "</td><td>" + esc(l.vat_code || "") + " " + esc(l.vat_role || "") + '</td><td class="n">' + (l.amount > 0 ? money(l.amount) : "") + '</td><td class="n">' + (l.amount < 0 ? money(-l.amount) : "") + "</td></tr>"; })) +
        '<div class="section"><h3>Reverse this journal</h3><p class="muted">Posted entries are never edited or deleted; a reversal posts the mirror image and both stay in the books. Invoice postings are corrected with a credit note instead.</p><div class="form-grid">' + field("rv-date", "Reversal date", inp("rv-date", today(), "date")) + field("rv-reason", "Reason", inp("rv-reason", "")) + '</div><div class="row"><button class="btn danger" id="rv-go">Post reversal</button></div><div id="rv-msg"></div></div>');
      on("rv-go", "click", function () { post("/journals/reverse", { id: j.id, date: val("rv-date"), reason: val("rv-reason") }).then(function () { F.closeModal(); F.route(); }).catch(fail("rv-msg")); });
    }).catch(fail("pg-msg"));
  }
  function journalForm(t, accts) {
    var opts = accountOptions(accts), n = 6, rows = [];
    for (var i = 0; i < n; i++) rows.push("<tr><td>" + sel("jl-a" + i, [["", "—"]].concat(opts), "") + "</td><td>" + inp("jl-d" + i, "") + "</td><td>" + inp("jl-dr" + i, "", "text", ' placeholder="0.00"') + "</td><td>" + inp("jl-cr" + i, "", "text", ' placeholder="0.00"') + "</td></tr>");
    t.innerHTML = '<div class="card"><div class="form-grid">' + field("j-date", "Date", inp("j-date", today(), "date")) + field("j-memo", "Narrative", inp("j-memo", "")) + field("j-src", "Source document (path in client archive)", inp("j-src", "02-books/")) + field("j-ref", "Reference", inp("j-ref", "")) +
      '</div><div class="section"><table class="t lines-editor"><thead><tr><th>Account</th><th>Description</th><th class="n">Debit</th><th class="n">Credit</th></tr></thead><tbody>' + rows.join("") + '</tbody></table></div><div class="row"><span id="j-tot" class="muted"></span><button class="btn primary" id="j-go">Post journal</button></div><div id="j-msg"></div></div>';
    function lines() { var out = []; for (var i = 0; i < n; i++) { var a = val("jl-a" + i), dr = val("jl-dr" + i), cr = val("jl-cr" + i); if (a && (dr || cr)) out.push({ account: a, description: val("jl-d" + i), debit: dr || undefined, credit: cr || undefined }); } return out; }
    $$("input", t).forEach(function (e) { e.addEventListener("input", function () { var d = 0, c = 0; lines().forEach(function (l) { d += Number(l.debit || 0); c += Number(l.credit || 0); }); $("#j-tot").textContent = "Debits " + pounds(d) + " · Credits " + pounds(c) + (Math.abs(d - c) < 0.005 ? " · balanced" : " · NOT balanced"); }); });
    on("j-go", "click", function () { post("/journals", { date: val("j-date"), memo: val("j-memo"), source_document: val("j-src"), reference: val("j-ref"), lines: lines() }).then(function (r) { msg("j-msg", "Posted journal " + (r.number || ""), true); }).catch(fail("j-msg")); });
  }
  function importPage(t) {
    t.innerHTML = '<div class="card"><h3>Switching to Folionyx from Xero / QuickBooks</h3><p class="muted">Bring a client\'s books from Xero or QuickBooks Online into Folionyx, in this order: chart of accounts → contacts → trial balance at the conversion date (opening balances) → open invoices and bills. Preview first; nothing is written until you commit. Each file is kept in <span class="mono">00-intake/software-migration/</span> as the source document. Follow the <a href="#/checklists/switching-to-folionyx-from-xero-quickbooks">switching checklist</a>.</p><div class="form-grid">' +
      field("im-type", "What are you importing?", sel("im-type", [["coa", "Chart of accounts"], ["contacts", "Contacts"], ["tb", "Trial balance (opening balances)"], ["invoices", "Invoices / bills"]], "coa")) +
      field("im-file", "CSV export", '<input id="im-file" type="file" accept=".csv,text/csv">') + field("im-date", "Conversion date (TB / open items)", inp("im-date", "", "date")) +
      field("im-kind", "Invoices are", sel("im-kind", [["sales", "Sales invoices (customers)"], ["purchase", "Bills (suppliers)"]], "sales")) +
      field("im-mode", "Invoice import mode", sel("im-mode", [["open_items", "Open items at conversion (use with a TB)"], ["transactions", "Full transactions (post sales/VAT)"]], "open_items")) +
      '</div><div class="row"><button class="btn" id="im-prev">Preview</button><button class="btn primary" id="im-go">Commit import</button></div><div id="im-msg"></div><div id="im-out" class="section"></div></div>';
    function payload() { return readFile($("#im-file")).then(function (f) { return { type: val("im-type"), text: f.text, filename: f.name, date: val("im-date"), conversion_date: val("im-date"), kind: val("im-kind"), mode: val("im-mode") }; }); }
    on("im-prev", "click", function () { payload().then(function (p) { return post("/import/preview", p); }).then(function (r) { $("#im-out").innerHTML = pre(JSON.stringify(r, null, 2).slice(0, 60000)); }).catch(fail("im-msg")); });
    on("im-go", "click", function () { if (!confirm("Commit this import into the books? Postings are immutable (correct by reversal).")) return; payload().then(function (p) { return post("/import/commit", p); }).then(function (r) { msg("im-msg", "Imported: " + JSON.stringify(r).slice(0, 300), true); }).catch(fail("im-msg")); });
  }

  // ---------- Invoices ----------
  routes.invoices = function (seg) {
    var tab = seg[0] || "sales";
    return shell("Invoices", "Sales invoices, bills and credit notes post to debtors/creditors control and VAT automatically. Corrections are credit notes, never edits.", true).then(function (b) {
      if (!b) return;
      $("#pg").innerHTML = tabs([["sales", "Sales invoices"], ["purchase", "Bills"], ["new", "New invoice / bill / credit note"]], tab) + '<div id="tab" class="section"></div>';
      bindTabs("invoices");
      var t = $("#tab");
      if (tab === "new") return Promise.all([get("/accounts"), get("/contacts")]).then(function (r) { invoiceForm(t, r[0], r[1]); });
      return get("/invoices?kind=" + tab).then(function (inv) {
        t.innerHTML = table(["Number", "Contact", "Date", "Due", "Type", "Net", "VAT", "Gross", "Outstanding", ""], inv.map(function (i) {
          return "<tr><td>" + esc(i.number) + "</td><td>" + esc(i.contact) + "</td><td>" + esc(i.date) + "</td><td>" + esc(i.due_date) + "</td><td>" + (i.is_credit ? '<span class="pill warn">credit note</span>' : "invoice") + (i.currency && i.currency !== "GBP" ? " " + esc(i.currency) : "") + '</td><td class="n">' + money(i.net) + '</td><td class="n">' + money(i.vat) + '</td><td class="n">' + money(i.gross) + '</td><td class="n">' + money(i.outstanding) + "</td><td>" + (i.outstanding > 0 && !i.is_credit ? '<button class="btn" data-pay="' + i.id + '" data-amt="' + (i.outstanding / 100).toFixed(2) + '">Record ' + (tab === "sales" ? "receipt" : "payment") + "</button>" : "") + "</td></tr>";
        }));
        $$("button[data-pay]").forEach(function (bt) { bt.addEventListener("click", function () { payDialog(bt.getAttribute("data-pay"), bt.getAttribute("data-amt")); }); });
      });
    });
  };
  function payDialog(id, amt) {
    get("/bank/accounts").then(function (banks) {
      openModal('<h2>Record payment</h2><div class="form-grid">' + field("py-date", "Date", inp("py-date", today(), "date")) + field("py-amt", "Amount", inp("py-amt", amt)) + field("py-bank", "Bank account", sel("py-bank", accountOptions(banks), "1200")) + field("py-src", "Source document", inp("py-src", "03-bank-statements/")) + field("py-ref", "Reference", inp("py-ref", "")) + '</div><div class="row"><button class="btn primary" id="py-go">Record</button></div><div id="py-msg"></div>');
      on("py-go", "click", function () { post("/payments", { invoice_id: id, date: val("py-date"), amount: val("py-amt"), bank_account: val("py-bank"), source_document: val("py-src"), reference: val("py-ref") }).then(function () { F.closeModal(); F.route(); }).catch(fail("py-msg")); });
    });
  }
  function invoiceForm(t, accts, contacts) {
    var inc = accountOptions(accts, function (a) { return a.type === "income"; }), exp = accountOptions(accts, function (a) { return a.type === "expense" || a.type === "fixed_asset"; }), n = 5;
    function rows(kind) { var out = []; for (var i = 0; i < n; i++) out.push("<tr><td>" + inp("il-d" + i, "") + "</td><td>" + sel("il-a" + i, [["", "—"]].concat(kind === "sales" ? inc : exp), "") + "</td><td>" + inp("il-n" + i, "", "text", ' placeholder="net 0.00"') + "</td><td>" + sel("il-v" + i, VAT_CODES, "S") + "</td></tr>"); return out.join(""); }
    t.innerHTML = '<div class="card"><div class="form-grid">' + field("iv-kind", "Kind", sel("iv-kind", [["sales", "Sales invoice"], ["purchase", "Bill (purchase invoice)"]], "sales")) + field("iv-credit", "Credit note?", '<input id="iv-credit" type="checkbox">') +
      field("iv-contact", "Contact", sel("iv-contact", contacts.map(function (c) { return [c.id, c.name]; }), "")) + field("iv-num", "Number", inp("iv-num", "")) + field("iv-date", "Date (tax point)", inp("iv-date", today(), "date")) + field("iv-due", "Due date", inp("iv-due", "", "date")) +
      field("iv-cur", "Currency", inp("iv-cur", "GBP")) + field("iv-fx", "FX rate (units per £1, if not GBP)", inp("iv-fx", "")) + field("iv-src", "Source document (path)", inp("iv-src", "04-sales-invoices/")) +
      '</div><div class="section"><table class="t lines-editor"><thead><tr><th>Description</th><th>Account</th><th class="n">Net</th><th>VAT code</th></tr></thead><tbody id="iv-rows">' + rows("sales") + '</tbody></table><p class="muted">VAT codes: S 20% · R 5% · Z zero · E exempt · O outside scope · RC reverse charge (bills) · PVA postponed import VAT · NIEU_S / NIEU_P Northern Ireland–EU goods.</p></div><div class="row"><button class="btn primary" id="iv-go">Post</button></div><div id="iv-msg"></div></div>';
    on("iv-kind", "change", function () { $("#iv-rows").innerHTML = rows(val("iv-kind")); $("#iv-src").value = val("iv-kind") === "sales" ? "04-sales-invoices/" : "05-purchase-invoices-receipts/"; });
    on("iv-go", "click", function () {
      var lines = []; for (var i = 0; i < n; i++) if (val("il-a" + i) && val("il-n" + i)) lines.push({ description: val("il-d" + i), account: val("il-a" + i), net: val("il-n" + i), vat_code: val("il-v" + i) });
      post("/invoices", { kind: val("iv-kind"), is_credit: val("iv-credit"), contact_id: val("iv-contact"), number: val("iv-num"), date: val("iv-date"), due_date: val("iv-due") || val("iv-date"), currency: val("iv-cur") || "GBP", fx_rate: val("iv-fx") || null, source_document: val("iv-src"), lines: lines })
        .then(function () { msg("iv-msg", "Posted", true); }).catch(fail("iv-msg"));
    });
  }

  // ---------- Bank ----------
  routes.bank = function (seg, params) {
    var tab = seg[0] || "lines";
    return shell("Bank", "Import CSV, OFX/QFX or CAMT.053 statements (duplicates are skipped), apply rules, accept suggested matches and reconcile.", true).then(function (b) {
      if (!b) return;
      return get("/bank/accounts").then(function (banks) {
        var acct = params.account || (banks[0] && banks[0].code) || "1200";
        $("#pg").innerHTML = '<div class="toolbar">' + field("bk-acct", "Bank account", sel("bk-acct", accountOptions(banks), acct)) + "</div>" + tabs([["lines", "Statement lines"], ["import", "Import statement"], ["rules", "Rules"], ["rec", "Reconciliation"], ["feeds", "Open Banking feeds"]], tab) + '<div id="tab" class="section"></div>';
        bindTabs("bank");
        on("bk-acct", "change", function () { location.hash = "#/bank/" + tab + "?account=" + val("bk-acct"); });
        var t = $("#tab");
        if (tab === "lines") return get("/bank/lines?account=" + acct).then(function (ls) {
          t.innerHTML = table(["Date", "Description", "Reference", "Amount", "Status", ""], ls.map(function (l) { return "<tr><td>" + esc(l.date) + "</td><td>" + esc(l.description) + "</td><td>" + esc(l.reference) + '</td><td class="n">' + money(l.amount) + '</td><td><span class="pill ' + (l.status === "matched" ? "ok" : l.status === "ignored" ? "" : "warn") + '">' + esc(l.status) + "</span></td><td>" + (l.status === "unmatched" ? '<button class="btn" data-line="' + l.id + '">Reconcile…</button>' : "") + "</td></tr>"; }));
          $$("button[data-line]").forEach(function (bt) { bt.addEventListener("click", function () { reconcileDialog(bt.getAttribute("data-line")); }); });
        });
        if (tab === "import") {
          t.innerHTML = '<div class="card"><div class="form-grid">' + field("bi-file", "Statement file (CSV, OFX, QFX, CAMT.053 XML)", '<input id="bi-file" type="file" accept=".csv,.ofx,.qfx,.xml">') + field("bi-fmt", "Format", sel("bi-fmt", [["", "Detect automatically"], ["csv", "CSV"], ["ofx", "OFX / QFX"], ["camt053", "CAMT.053"]], "")) + '</div><p class="muted">A copy is saved in <span class="mono">03-bank-statements/</span> and used as the source document. Lines already imported (same FITID, or same date/amount/description/reference) are skipped.</p><div class="row"><button class="btn primary" id="bi-go">Import</button></div><div id="bi-msg"></div></div>';
          on("bi-go", "click", function () { readFile($("#bi-file")).then(function (f) { return post("/bank/import", { account: acct, filename: f.name, text: f.text, format: val("bi-fmt") || null }); }).then(function (r) { msg("bi-msg", "Import finished: " + JSON.stringify(r), true); }).catch(fail("bi-msg")); });
        }
        if (tab === "rules") return Promise.all([get("/bank/rules"), get("/accounts")]).then(function (r) {
          t.innerHTML = '<div class="card"><h3>New rule</h3><div class="form-grid">' + field("br-name", "Name", inp("br-name", "")) + field("br-text", "Description contains", inp("br-text", "")) + field("br-dir", "Direction", sel("br-dir", ["any", "in", "out"], "out")) + field("br-acct", "Post to account", sel("br-acct", accountOptions(r[1]), "")) + field("br-vat", "VAT code", sel("br-vat", VAT_CODES, "O")) + '</div><div class="row"><button class="btn primary" id="br-go">Add rule</button></div><div id="br-msg"></div></div><div class="section">' +
            table(["Name", "Matches", "Direction", "Account", "VAT"], r[0].map(function (x) { return "<tr><td>" + esc(x.name) + "</td><td>" + esc(x.match_text) + "</td><td>" + esc(x.direction) + "</td><td>" + esc(x.account_code) + "</td><td>" + esc(x.vat_code) + "</td></tr>"; })) + "</div>";
          on("br-go", "click", function () { post("/bank/rules", { name: val("br-name"), match_text: val("br-text"), direction: val("br-dir"), account_code: val("br-acct"), vat_code: val("br-vat") }).then(function () { F.route(); }).catch(fail("br-msg")); });
        });
        if (tab === "rec") {
          t.innerHTML = '<div class="card"><div class="form-grid">' + field("rc-date", "Statement date", inp("rc-date", today(), "date")) + field("rc-bal", "Closing balance per statement", inp("rc-bal", "")) + '</div><div class="row"><button class="btn primary" id="rc-go">Reconcile</button></div><div id="rc-out"></div></div>';
          on("rc-go", "click", function () {
            get("/bank/rec?account=" + acct + "&as_of=" + val("rc-date") + (val("rc-bal") ? "&statement_balance=" + encodeURIComponent(val("rc-bal")) : "")).then(function (r) {
              $("#rc-out").innerHTML = '<div class="section ' + (r.reconciled ? "okmsg" : "err") + '">' + (r.reconciled ? "Reconciled" : "Not reconciled — difference " + money(r.difference) + (r.unmatched_statement_lines.length ? " · " + r.unmatched_statement_lines.length + " statement line(s) still to explain" : "")) + "</div>" +
                table(["Item", "Amount"], [["Balance per ledger", r.ledger_balance], ["Balance per statement", r.statement_balance], ["Statement lines imported to date", r.statement_lines_total]].map(function (x) { return "<tr><td>" + x[0] + '</td><td class="n">' + money(x[1]) + "</td></tr>"; })) +
                "<h3>Unpresented ledger items</h3>" + table(["Date", "Journal", "Memo", "Amount"], (r.unpresented || []).map(function (u) { return "<tr><td>" + esc(u.date) + "</td><td>" + esc(u.number) + "</td><td>" + esc(u.memo) + '</td><td class="n">' + money(u.amount) + "</td></tr>"; })) +
                "<h3>Statement lines not yet matched</h3>" + table(["Date", "Description", "Amount"], (r.unmatched_statement_lines || []).map(function (u) { return "<tr><td>" + esc(u.date) + "</td><td>" + esc(u.description) + '</td><td class="n">' + money(u.amount) + "</td></tr>"; }));
            }).catch(fail("rc-out"));
          });
        }
        if (tab === "feeds") return api("/api/engine/status").then(function (s) {
          t.innerHTML = '<div class="note">Direct bank feeds need a contract with a regulated Open Banking provider (AISP). Folionyx has connector stubs for TrueLayer, Yapily and GoCardless that stay disabled until credentials are exported as environment variables and FOLIONYX_OPENBANKING=1 is set. Live calls are not implemented yet — import statements meanwhile.</div>' +
            table(["Provider", "Environment variables", "State", "Note"], s.open_banking.map(function (p) { return "<tr><td>" + esc(p.name) + '</td><td class="mono">' + esc(p.env_vars.join(", ")) + '</td><td><span class="pill ' + (p.enabled ? "ok" : "") + '">' + esc(p.state) + "</span></td><td>" + esc(p.warning || "") + "</td></tr>"; }));
        });
      });
    });
  };
  function reconcileDialog(lineId) {
    Promise.all([get("/bank/suggestions?line=" + lineId), get("/accounts")]).then(function (r) {
      var s = r[0], l = s.line;
      openModal("<h2>Reconcile statement line</h2><p>" + esc(l.date) + " · " + esc(l.description) + " · <strong>" + money(l.amount) + "</strong></p><h3>Suggested matches</h3>" +
        table(["Suggestion", "Score", ""], s.suggestions.map(function (x, i) { return "<tr><td>" + esc(x.label) + '</td><td class="n">' + x.score + '</td><td><button class="btn primary" data-sug="' + i + '">Accept</button></td></tr>'; })) +
        '<h3>Or create a new entry</h3><div class="form-grid">' + field("rl-acct", "Account", sel("rl-acct", accountOptions(r[1]), "")) + field("rl-vat", "VAT code", sel("rl-vat", VAT_CODES, "O")) + field("rl-memo", "Memo", inp("rl-memo", l.description)) + '</div><div class="row"><button class="btn" id="rl-ign">Ignore line…</button><button class="btn primary" id="rl-create">Create and match</button></div><div id="rl-msg"></div>');
      function done() { F.closeModal(); F.route(); }
      $$("button[data-sug]").forEach(function (bt) { bt.addEventListener("click", function () { var x = s.suggestions[Number(bt.getAttribute("data-sug"))], body = { line_id: lineId };
        if (x.type === "invoice") { body.action = "invoice"; body.invoice_id = x.invoice_id; } else if (x.type === "ledger") { body.action = "existing"; body.journal_id = x.journal_id; } else { body.action = "rule"; body.rule_id = x.rule_id; }
        post("/bank/match", body).then(done).catch(fail("rl-msg")); }); });
      on("rl-create", "click", function () { post("/bank/match", { action: "create", line_id: lineId, account_code: val("rl-acct"), vat_code: val("rl-vat"), memo: val("rl-memo") }).then(done).catch(fail("rl-msg")); });
      on("rl-ign", "click", function () { var why = prompt("Why ignore this line? (e.g. duplicate on statement)"); if (why) post("/bank/match", { action: "ignore", line_id: lineId, reason: why }).then(done).catch(fail("rl-msg")); });
    }).catch(fail("pg-msg"));
  }

  // ---------- Reports ----------
  routes.reports = function (seg, params) {
    var tab = seg[0] || "tb";
    return shell("Reports", "Trial balance, profit and loss and balance sheet (Companies Act formats for FRS 102 / FRS 105), general ledger, aged debtors/creditors and corporation tax.", true).then(function (b) {
      if (!b) return;
      var fy = (b.settings && b.settings.fy_start) || today().slice(0, 4) + "-01-01";
      var from = params.from || fy, to = params.to || today();
      $("#pg").innerHTML = tabs([["tb", "Trial balance"], ["pl", "Profit and loss"], ["bs", "Balance sheet"], ["gl", "General ledger"], ["aged-debtors", "Aged debtors"], ["aged-creditors", "Aged creditors"], ["ct", "Corporation tax"]], tab) +
        '<div class="toolbar section">' + field("r-from", "From", inp("r-from", from, "date")) + field("r-to", "To / as at", inp("r-to", to, "date")) + (tab === "gl" ? field("r-code", "Account", inp("r-code", params.code || "1200")) : "") + (tab === "ct" ? field("r-ca", "Capital allowances £", inp("r-ca", params.ca || "0")) + field("r-assoc", "Associated companies", inp("r-assoc", params.assoc || "0")) : "") + '<button class="btn primary" id="r-go">Run</button><button class="btn" id="r-print">Print</button></div><div id="tab"></div>';
      bindTabs("reports");
      on("r-go", "click", function () { location.hash = "#/reports/" + tab + "?from=" + val("r-from") + "&to=" + val("r-to") + (tab === "gl" ? "&code=" + val("r-code") : "") + (tab === "ct" ? "&ca=" + val("r-ca") + "&assoc=" + val("r-assoc") : ""); });
      on("r-print", "click", function () { window.print(); });
      var t = $("#tab");
      if (tab === "tb") return get("/reports/tb?as_of=" + to).then(function (r) {
        t.innerHTML = '<div class="' + (r.balanced ? "okmsg" : "err") + '">' + (r.balanced ? "Balanced" : "NOT balanced") + "</div>" + table(["Code", "Account", "Type", "Debit", "Credit"], r.rows.map(function (x) { return "<tr><td>" + esc(x.code) + "</td><td>" + esc(x.name) + "</td><td>" + esc(x.type) + '</td><td class="n">' + (x.debit ? money(x.debit) : "") + '</td><td class="n">' + (x.credit ? money(x.credit) : "") + "</td></tr>"; }).concat(['<tr class="tot"><td></td><td>Total</td><td></td><td class="n">' + money(r.total_debit) + '</td><td class="n">' + money(r.total_credit) + "</td></tr>"]));
      });
      if (tab === "pl") return get("/reports/pl?from=" + from + "&to=" + to).then(function (r) {
        t.innerHTML = '<p class="muted">' + esc(r.format) + "</p>" + table(["", "Amount"], r.lines.map(function (l) { return '<tr class="' + (l.kind === "subtotal" ? "sub" : l.kind === "total" ? "tot" : "") + '"><td>' + esc(l.label) + (l.kind === "warning" ? ' <span class="pill bad">check</span>' : "") + (l.accounts && l.accounts.length ? '<div class="muted" style="font-size:11.5px">' + l.accounts.map(function (a) { return esc(a.code + " " + a.name + " " + money(a.amount)); }).join(" · ") + "</div>" : "") + '</td><td class="n">' + money(l.amount) + "</td></tr>"; }));
      });
      if (tab === "bs") return get("/reports/bs?as_of=" + to).then(function (r) {
        var L = [["Called up share capital not paid", r.called_up_share_capital_not_paid], ["Fixed assets", r.fixed_assets], ["Current assets", r.current_assets], ["Prepayments and accrued income", r.prepayments_accrued_income], ["Creditors: amounts falling due within one year", -r.creditors_within_one_year], ["Net current assets (liabilities)", r.net_current_assets, "sub"], ["Total assets less current liabilities", r.total_assets_less_current_liabilities, "sub"], ["Creditors: amounts falling due after more than one year", -r.creditors_after_one_year], ["Provisions for liabilities", -r.provisions], ["Accruals and deferred income", -r.accruals_deferred_income], ["Net assets", r.net_assets, "tot"], ["Called up share capital", r.share_capital], ["Other reserves", r.other_reserves], ["Profit and loss account", r.retained_earnings], ["Capital and reserves", r.capital_and_reserves, "tot"]];
        t.innerHTML = '<p class="muted">' + esc(r.format) + " · " + (r.balanced ? '<span class="pill ok">balances</span>' : '<span class="pill bad">does not balance</span>') + "</p>" + (r.warnings || []).map(function (w) { return '<div class="err">' + esc(w) + "</div>"; }).join("") + table(["", "Amount"], L.filter(function (x) { return x[1] || x[2]; }).map(function (x) { return '<tr class="' + (x[2] || "") + '"><td>' + esc(x[0]) + '</td><td class="n">' + money(x[1]) + "</td></tr>"; }));
      });
      if (tab === "gl") return get("/reports/gl?code=" + encodeURIComponent(params.code || "1200") + "&from=" + from + "&to=" + to).then(function (r) {
        t.innerHTML = "<h3>" + esc(r.account.code + " " + r.account.name) + "</h3><p>Opening balance " + money(r.opening) + "</p>" + table(["Date", "Journal", "Memo", "Description", "Debit", "Credit", "Balance"], r.rows.map(function (x) { return "<tr><td>" + esc(x.date) + "</td><td>" + esc(x.number) + "</td><td>" + esc(x.memo) + "</td><td>" + esc(x.description || "") + '</td><td class="n">' + (x.amount > 0 ? money(x.amount) : "") + '</td><td class="n">' + (x.amount < 0 ? money(-x.amount) : "") + '</td><td class="n">' + money(x.balance) + "</td></tr>"; })) + "<p><strong>Closing balance " + money(r.closing) + "</strong></p>";
      });
      if (tab.indexOf("aged-") === 0) return get("/reports/aged?kind=" + tab.slice(5) + "&as_of=" + to).then(function (r) {
        t.innerHTML = '<p class="' + (r.reconciles ? "okmsg" : "err") + '">Control account ' + money(r.control_balance) + (r.reconciles ? " agrees to the ledger" : " does NOT agree") + "</p>" + table(["Contact"].concat(r.buckets).concat(["Total"]), r.contacts.map(function (c) { return "<tr><td>" + esc(c.contact) + "</td>" + r.buckets.map(function (k) { return '<td class="n">' + money(c[k]) + "</td>"; }).join("") + '<td class="n">' + money(c.total) + "</td></tr>"; }).concat(['<tr class="tot"><td>Total</td>' + r.buckets.map(function (k) { return '<td class="n">' + money(r.totals[k]) + "</td>"; }).join("") + '<td class="n">' + money(r.totals.total) + "</td></tr>"]));
      });
      if (tab === "ct") return get("/reports/ct?from=" + from + "&to=" + to + "&capital_allowances=" + (params.ca || 0) + "&associates=" + (params.assoc || 0)).then(function (c) {
        t.innerHTML = '<div class="note">' + esc(c.status) + "</div>" + table(["", "£"], [["Profit before tax", c.profit_before_tax]].concat(c.addbacks.map(function (a) { return ["Add back: " + a.reason + " (" + a.code + ")", a.amount]; })).concat([["Less capital allowances", -c.capital_allowances], ["Taxable total profits", c.taxable_total_profits]]).concat(c.financial_years.map(function (p) { return ["FY" + p.fy + " (" + p.days + " days, " + p.basis + ")", p.tax]; })).concat([["Marginal relief", c.marginal_relief], ["Corporation tax", c.corporation_tax]]).map(function (x) { return "<tr><td>" + esc(x[0]) + '</td><td class="n">' + pounds(x[1]) + "</td></tr>"; }));
      });
    });
  };

  // ---------- VAT / MTD ----------
  function vatBoxes(bx) {
    var L = [["1", "VAT due on sales and other outputs", bx.vatDueSales, 1], ["2", "VAT due on acquisitions (NI from EU)", bx.vatDueAcquisitions, 1], ["3", "Total VAT due", bx.totalVatDue, 1], ["4", "VAT reclaimed on purchases", bx.vatReclaimedCurrPeriod, 1], ["5", "Net VAT to pay / reclaim", bx.netVatDue, 1], ["6", "Total sales ex VAT", bx.totalValueSalesExVAT, 0], ["7", "Total purchases ex VAT", bx.totalValuePurchasesExVAT, 0], ["8", "Goods supplied to EU (NI)", bx.totalValueGoodsSuppliedExVAT, 0], ["9", "Acquisitions from EU (NI)", bx.totalAcquisitionsExVAT, 0]];
    return '<div class="boxes section">' + L.map(function (x) { return '<div class="card"><div class="k">Box ' + x[0] + " · " + x[1] + '</div><div class="v">£' + (x[3] ? money(x[2]) : Number(x[2]).toLocaleString("en-GB")) + "</div></div>"; }).join("") + "</div>";
  }
  routes.vat = function (seg, params) {
    return shell("VAT / MTD", "9-box VAT return from the ledger, Making Tax Digital submission (HMRC sandbox by default) and MTD Income Tax updates. Every submission needs a named approver first.", true).then(function (b) {
      if (!b) return;
      var s = b.settings || {};
      return get("/hmrc/status").then(function (st) {
        var from = params.from || (s.fy_start || today().slice(0, 4) + "-01-01"), to = params.to || today();
        $("#pg").innerHTML = '<div class="card"><h3>HMRC connection</h3><p>Environment: <span class="pill ' + (st.environment === "sandbox" ? "warn" : "bad") + '">' + esc(st.environment) + "</span> · application credentials " + (st.credentials_present ? '<span class="pill ok">set</span>' : '<span class="pill bad">not set (export HMRC_CLIENT_ID / HMRC_CLIENT_SECRET)</span>') + " · signed-in scopes: " + (st.connected_scopes.length ? esc(st.connected_scopes.join(", ")) : "none") + '</p><div class="toolbar"><button class="btn" id="h-vat">Connect to HMRC (VAT)</button><button class="btn" id="h-itsa">Connect to HMRC (Income Tax)</button><button class="btn" id="h-fraud">Check fraud-prevention headers</button></div><div id="h-msg"></div></div>' +
          '<div class="card section"><h3>VAT return</h3><div class="form-grid">' + field("v-vrn", "VRN", inp("v-vrn", s.vrn || "")) + field("v-from", "Period from", inp("v-from", from, "date")) + field("v-to", "Period to", inp("v-to", to, "date")) + field("v-key", "Period key (from obligations)", inp("v-key", params.key || "")) + '</div><div class="toolbar section"><button class="btn" id="v-calc">Calculate 9 boxes</button><button class="btn" id="v-obl">Get obligations from HMRC</button><button class="btn" id="v-view">View submitted return</button><button class="btn primary" id="v-prep">Prepare for approval</button></div><div id="v-msg"></div><div id="v-out"></div></div>' +
          '<div class="card section"><h3>MTD Income Tax (self-employment, sole-trader chart)</h3><div class="form-grid">' + field("i-nino", "NINO", inp("i-nino", s.nino || "")) + field("i-bid", "Business ID", inp("i-bid", s.itsa_business_id || "")) + field("i-ty", "Tax year", inp("i-ty", "2026-27")) + field("i-from", "From (tax year start)", inp("i-from", "2026-04-06", "date")) + field("i-to", "To (quarter end)", inp("i-to", "2026-07-05", "date")) + '</div><div class="toolbar section"><button class="btn" id="i-obl">Get obligations</button><button class="btn primary" id="i-prep">Prepare cumulative update for approval</button></div><div id="i-msg"></div><div id="i-out"></div></div>';
        function connect(scope) { post("/hmrc/connect", { scope: scope }).then(function (x) { window.open(x.authorize_url, "_blank", "noopener"); msg("h-msg", "Sign in to HMRC in the new tab (" + x.environment + "). You will come back here afterwards.", true); }).catch(fail("h-msg")); }
        on("h-vat", "click", function () { connect("read:vat write:vat"); });
        on("h-itsa", "click", function () { connect("read:self-assessment write:self-assessment"); });
        on("h-fraud", "click", function () { post("/hmrc/fraud-check", { client_info: clientInfo(), remote: true }).then(function (x) { $("#h-msg").innerHTML = (x.problems.length ? '<div class="err">' + esc(x.problems.join("; ")) + "</div>" : '<div class="okmsg">Local checks passed.</div>') + pre(x); }).catch(fail("h-msg")); });
        on("v-calc", "click", function () { get("/reports/vat?from=" + val("v-from") + "&to=" + val("v-to")).then(function (v) { $("#v-out").innerHTML = vatBoxes(v.boxes) + '<p class="muted">' + esc(v.basis) + "</p>"; }).catch(fail("v-msg")); });
        on("v-obl", "click", function () { post("/hmrc/vat/obligations", { vrn: val("v-vrn"), from: val("v-from"), to: val("v-to"), client_info: clientInfo() }).then(function (x) { var ob = (x.data && x.data.obligations) || [];
          $("#v-out").innerHTML = x.error ? pre(x) : table(["Period key", "Start", "End", "Due", "Status", ""], ob.map(function (o) { return "<tr><td>" + esc(o.periodKey) + "</td><td>" + esc(o.start) + "</td><td>" + esc(o.end) + "</td><td>" + esc(o.due) + "</td><td>" + esc(o.status) + '</td><td><button class="btn" data-ob="' + esc(o.periodKey) + '" data-s="' + esc(o.start) + '" data-e="' + esc(o.end) + '">Use</button></td></tr>'; }));
          $$("button[data-ob]").forEach(function (bt) { bt.addEventListener("click", function () { $("#v-key").value = bt.getAttribute("data-ob"); $("#v-from").value = bt.getAttribute("data-s"); $("#v-to").value = bt.getAttribute("data-e"); }); }); }).catch(fail("v-msg")); });
        on("v-view", "click", function () { post("/hmrc/vat/view", { vrn: val("v-vrn"), period_key: val("v-key"), client_info: clientInfo() }).then(function (x) { $("#v-out").innerHTML = pre(x); }).catch(fail("v-msg")); });
        on("v-prep", "click", function () { post("/hmrc/vat/prepare", { vrn: val("v-vrn"), from: val("v-from"), to: val("v-to"), period_key: val("v-key") }).then(function (x) { $("#v-out").innerHTML = vatBoxes(x.boxes) + '<div class="okmsg">Approval ' + esc(x.approval.approval_ref) + ' requested. A named approver must approve it on the <a href="#/approvals">Approvals</a> page; the return is then submitted from there.</div><div class="note">' + esc(x.declaration) + "</div>"; }).catch(fail("v-msg")); });
        on("i-obl", "click", function () { post("/hmrc/itsa/obligations", { nino: val("i-nino"), business_id: val("i-bid"), type_of_business: "self-employment", client_info: clientInfo() }).then(function (x) { $("#i-out").innerHTML = pre(x); }).catch(fail("i-msg")); });
        on("i-prep", "click", function () { post("/hmrc/itsa/prepare", { nino: val("i-nino"), business_id: val("i-bid"), tax_year: val("i-ty"), from: val("i-from"), to: val("i-to") }).then(function (x) { $("#i-out").innerHTML = '<div class="okmsg">Approval ' + esc(x.approval.approval_ref) + ' requested — approve and submit on the <a href="#/approvals">Approvals</a> page.</div>' + (x.unmapped_accounts.length ? '<div class="err">Accounts not mapped to Self Employment API fields: ' + esc(x.unmapped_accounts.join(", ")) + "</div>" : "") + pre(x.body); }).catch(fail("i-msg")); });
      });
    });
  };

  // ---------- Payroll ----------
  function rtiResult(x) { return '<div class="' + (x.validation.ok ? "okmsg" : "err") + '">' + (x.validation.ok ? "Valid. " : "Invalid: " + esc(x.validation.errors.join("; ")) + " ") + esc((x.validation.notes || []).join(" ")) + "</div>" + (x.approval ? '<div class="okmsg">Approval ' + esc(x.approval.approval_ref) + ' requested — approve and send from <a href="#/approvals">Approvals</a>.</div>' : "") + pre(x.xml); }
  function runDialog(id) {
    get("/payroll/run/" + id).then(function (r) {
      openModal("<h2>Pay run " + esc(r.tax_year) + " " + esc(r.frequency) + " period " + esc(r.period_no) + ' <span class="pill ' + (r.status === "posted" ? "ok" : "warn") + '">' + esc(r.status) + "</span></h2>" +
        table(["Employee", "Gross", "Tax", "NIC (ee)", "NIC (er)", "Loans", "Pension", "Net", ""], r.payslips.map(function (s) { return "<tr><td>" + esc(s.name) + (s.nmw && s.nmw.ok === false ? ' <span class="pill bad">below NMW</span>' : "") + '</td><td class="n">' + pounds(s.total_pay) + '</td><td class="n">' + pounds(s.tax) + '</td><td class="n">' + pounds(s.ee_nic) + '</td><td class="n">' + pounds(s.er_nic) + '</td><td class="n">' + pounds(Number(s.student_loan) + Number(s.postgrad_loan)) + '</td><td class="n">' + pounds(s.pension_ee) + '</td><td class="n">' + pounds(s.net_pay) + '</td><td><a class="btn" target="_blank" rel="noopener" href="' + base() + "/payroll/payslip/" + r.id + "/" + s.employee_id + '">Payslip</a></td></tr>'; })) +
        '<div class="row">' + (r.status !== "posted" ? '<button class="btn primary" id="rd-post">Post payroll journal</button>' : "") + '<button class="btn" id="rd-fps">Generate FPS</button><button class="btn primary" id="rd-fpsa">FPS: request approval</button></div><div id="rd-msg"></div>');
      on("rd-post", "click", function () { post("/payroll/post", { run_id: r.id }).then(function () { F.closeModal(); F.route(); }).catch(fail("rd-msg")); });
      function fps(req) { post("/rti/fps", { run_id: r.id, request_approval: req }).then(function (x) { $("#rd-msg").innerHTML = rtiResult(x); }).catch(fail("rd-msg")); }
      on("rd-fps", "click", function () { fps(false); }); on("rd-fpsa", "click", function () { fps(true); });
    }).catch(fail("pg-msg"));
  }
  routes.payroll = function (seg) {
    var tab = seg[0] || "runs";
    return shell("Payroll", "Rate tables by tax year (2026/27 confirmed; 2027/28 with PENDING items flagged). PAYE (cumulative and week 1/month 1; rUK, Scottish and Welsh codes), NIC by category letter, student and postgraduate loans, auto-enrolment, SSP/SMP, NMW checks, payslips, payroll journal and RTI FPS/EPS.", true).then(function (b) {
      if (!b) return;
      $("#pg").innerHTML = tabs([["runs", "Pay runs"], ["new", "New pay run"], ["employees", "Employees"], ["add", "Add employee"], ["calc", "Calculator"], ["eps", "EPS"], ["eyu", "Year-end corrections"], ["cis", "CIS"], ["p11d", "P11D / P11D(b)"], ["rates", "Rates by tax year"]], tab) + '<div id="tab" class="section"></div>';
      bindTabs("payroll");
      var t = $("#tab");
      if (tab === "runs") return get("/payroll/runs").then(function (runs) {
        t.innerHTML = table(["Tax year", "Frequency", "Period", "Pay date", "Status", ""], runs.map(function (r) { return "<tr><td>" + esc(r.tax_year) + "</td><td>" + esc(r.frequency) + "</td><td>" + esc(r.period_no) + "</td><td>" + esc(r.pay_date) + '</td><td><span class="pill ' + (r.status === "posted" ? "ok" : "warn") + '">' + esc(r.status) + '</span></td><td><button class="btn" data-run="' + r.id + '">Open</button></td></tr>'; }));
        $$("button[data-run]").forEach(function (bt) { bt.addEventListener("click", function () { runDialog(bt.getAttribute("data-run")); }); });
      });
      if (tab === "new") return get("/payroll/employees").then(function (emps) {
        t.innerHTML = '<div class="card"><div class="form-grid">' + field("pr-per", "Tax period (month 1 = to 5 May)", inp("pr-per", "1", "number")) + field("pr-date", "Pay date", inp("pr-date", today(), "date")) + field("pr-freq", "Frequency", sel("pr-freq", ["monthly", "weekly", "fortnightly", "four_weekly"], "monthly")) + field("pr-src", "Source document (pay instructions / timesheets)", inp("pr-src", "06-payroll/")) + field("pr-ov", "PENDING-rate override approval (only for 2027/28 items not yet published)", inp("pr-ov", "")) + '</div><div id="pr-warn"></div>' +
          '<div class="section"><table class="t"><thead><tr><th>Employee</th><th>Gross this period (blank = salary)</th><th>Hours</th><th>SSP days</th><th>AWE</th><th>SMP</th><th>Payrolled benefits £ this period (car=; car_fuel=; van=; van_fuel=; medical=; other=)</th><th>Car data: make | first registered | CO2 | fuel F/D/A | reg | list price | available from | cash equivalent</th></tr></thead><tbody>' + emps.map(function (e) { return "<tr><td>" + esc(e.forename + " " + e.surname) + " (" + esc(e.tax_code) + ", " + esc(e.ni_letter) + ")</td><td>" + inp("pg-" + e.id, "") + "</td><td>" + inp("ph-" + e.id, "") + "</td><td>" + inp("ps-" + e.id, "") + "</td><td>" + inp("pa-" + e.id, "") + "</td><td>" + inp("pm-" + e.id, "") + "</td><td>" + inp("pb-" + e.id, "") + "</td><td>" + inp("pc-" + e.id, "") + "</td></tr>"; }).join("") + '</tbody></table><p class="muted">From 6 April 2027 cars, car fuel, vans, van fuel and medical benefits must be payrolled (other benefits from 6 April 2028). Payrolled benefits are taxed through PAYE (tax limited to 50% of cash pay); for 2027/28 Class 1A NICs are worked out in real time and reported on the FPS.</p></div><div class="row"><button class="btn primary" id="pr-go">Calculate (draft)</button></div><div id="pr-msg"></div></div>';
        var pbik = function (id) { var b = {}, txt = val("pb-" + id), car = val("pc-" + id); if (!txt && !car) return undefined;
          (txt || "").split(";").forEach(function (kv) { var p = kv.split("="); if (p.length === 2 && p[0].trim()) b[p[0].trim()] = p[1].trim(); });
          if (car) { var c = car.split("|").map(function (x) { return x.trim(); }); b.cars = [{ make: c[0], first_registered: c[1], co2: c[2], fuel: c[3], id: c[4], price: c[5], available_from: c[6], cash_equivalent: c[7] }]; }
          return b; };
        on("pr-go", "click", function () { var items = {}; emps.forEach(function (e) { items[e.id] = { gross: val("pg-" + e.id) || null, hours: val("ph-" + e.id) || null, ssp_days: val("ps-" + e.id) || 0, awe: val("pa-" + e.id) || null, smp: val("pm-" + e.id) || 0, benefits: pbik(e.id) }; });
          post("/payroll/run", { period: val("pr-per"), pay_date: val("pr-date"), frequency: val("pr-freq"), source_document: val("pr-src"), items: items, override_ref: val("pr-ov") || undefined }).then(function (r) { runDialog(r.run_id); }).catch(fail("pr-msg")); });
        var warnYear = function () { post("/payroll/rates", { pay_date: val("pr-date") }).then(function (r) { $("#pr-warn").innerHTML = r.warnings.length ? '<div class="err"><strong>Tax year ' + esc(r.tax_year) + ': rates not all final.</strong> PENDING items block a live run unless an approved override supplies them; ANNOUNCED / PROPOSED / DERIVED items are used but are not yet final. See the Rates tab.</div>' : ""; }).catch(function () {}); };
        on("pr-date", "change", warnYear); warnYear();
      });
      if (tab === "employees") return get("/payroll/employees").then(function (emps) {
        t.innerHTML = table(["Payroll ID", "Name", "Tax code", "NI", "Loans", "Pension", "Salary", "Start"], emps.map(function (e) { return "<tr><td>" + esc(e.payroll_id) + "</td><td>" + esc(e.forename + " " + e.surname) + (e.director ? ' <span class="pill">director</span>' : "") + "</td><td>" + esc(e.tax_code) + (e.week1month1 ? " W1/M1" : "") + "</td><td>" + esc(e.ni_letter) + "</td><td>" + esc((e.student_loan ? "Plan " + e.student_loan : "") + (e.postgrad_loan ? " PGL" : "")) + "</td><td>" + esc(e.ae_status || "") + " " + esc(e.pension_ee_pct || "") + "/" + esc(e.pension_er_pct || "") + '%</td><td class="n">' + (e.annual_salary ? money(e.annual_salary) : "") + "</td><td>" + esc(e.start_date) + "</td></tr>"; }));
      });
      if (tab === "add") {
        var f = [["payroll_id", "Payroll ID"], ["forename", "Forename"], ["surname", "Surname"], ["nino", "NINO"], ["dob", "Date of birth", "date"], ["gender", "Gender (M/F, as HMRC holds)"], ["address", "Address"], ["postcode", "Postcode"], ["start_date", "Start date", "date"], ["tax_code", "Tax code"], ["ni_letter", "NI category letter"], ["student_loan", "Student loan plan (1/2/4/5 or blank)"], ["annual_salary", "Annual salary £"], ["hourly_rate", "Hourly rate £"], ["pension_ee_pct", "Employee pension %"], ["pension_er_pct", "Employer pension %"], ["source_document", "Starter checklist / P45 path"]];
        t.innerHTML = '<div class="card"><div class="form-grid">' + f.map(function (x) { return field("e-" + x[0], x[1], inp("e-" + x[0], x[0] === "tax_code" ? "1257L" : x[0] === "ni_letter" ? "A" : x[0] === "source_document" ? "06-payroll/" : "", x[2] || "text")); }).join("") + field("e-w1", "Week 1 / Month 1", '<input id="e-w1" type="checkbox">') + field("e-pgl", "Postgraduate loan", '<input id="e-pgl" type="checkbox">') + field("e-dir", "Director", '<input id="e-dir" type="checkbox">') + field("e-scheme", "Pension scheme", sel("e-scheme", [["relief_at_source", "Relief at source"], ["net_pay", "Net pay arrangement"]], "relief_at_source")) + field("e-ae", "Auto-enrolment status", sel("e-ae", ["enrolled", "opted_out", "opted_in", "postponed", "not_eligible"], "enrolled")) + '</div><div class="row"><button class="btn primary" id="e-go">Add employee</button></div><div id="e-msg"></div></div>';
        on("e-go", "click", function () { var e = {}; f.forEach(function (x) { e[x[0]] = val("e-" + x[0]); }); e.annual_salary = e.annual_salary ? Math.round(Number(e.annual_salary) * 100) : null; e.hourly_rate = e.hourly_rate ? Math.round(Number(e.hourly_rate) * 100) : null; e.week1month1 = val("e-w1"); e.postgrad_loan = val("e-pgl"); e.director = val("e-dir"); e.pension_scheme = val("e-scheme"); e.ae_status = val("e-ae"); e.pay_frequency = "monthly";
          post("/payroll/employees", { employee: e }).then(function () { location.hash = "#/payroll/employees"; }).catch(fail("e-msg")); });
      }
      if (tab === "calc") {
        t.innerHTML = '<div class="card"><p class="muted">Quick what-if calculation; nothing is saved.</p><div class="form-grid">' + field("q-code", "Tax code", inp("q-code", "1257L")) + field("q-ni", "NI letter", inp("q-ni", "A")) + field("q-gross", "Gross pay £", inp("q-gross", "3000")) + field("q-per", "Period", inp("q-per", "1", "number")) + field("q-freq", "Frequency", sel("q-freq", ["monthly", "weekly", "fortnightly", "four_weekly"], "monthly")) + field("q-sl", "Student loan plan", inp("q-sl", "")) + field("q-dob", "Date of birth", inp("q-dob", "1990-01-01", "date")) + '</div><div class="row"><button class="btn primary" id="q-go">Calculate</button></div><div id="q-out"></div></div>';
        on("q-go", "click", function () { post("/payroll/calc", { employee: { tax_code: val("q-code"), ni_letter: val("q-ni"), student_loan: val("q-sl"), dob: val("q-dob") }, gross: val("q-gross"), period: val("q-per"), frequency: val("q-freq"), pay_date: today() }).then(function (r) {
          $("#q-out").innerHTML = table(["Item", "Amount"], [["Gross", r.gross], ["Taxable pay", r.taxable_pay], ["Income tax", r.tax], ["Employee NIC", r.ee_nic], ["Employer NIC", r.er_nic], ["Student loan", r.student_loan], ["Pension (employee)", r.pension_ee], ["Pension (employer)", r.pension_er], ["Net pay", r.net_pay]].map(function (x) { return "<tr><td>" + x[0] + '</td><td class="n">' + pounds(x[1]) + "</td></tr>"; })); }).catch(fail("q-out")); });
      }
      if (tab === "eps") {
        t.innerHTML = '<div class="card"><div class="form-grid">' + field("ep-ty", "Tax year", inp("ep-ty", "2026-27")) + field("ep-m", "Tax month", inp("ep-m", "1", "number")) + field("ep-nf", "No payment from (YYYY-MM-06)", inp("ep-nf", "", "date")) + field("ep-nt", "No payment to (YYYY-MM-05)", inp("ep-nt", "", "date")) + field("ep-ea", "Claim Employment Allowance", '<input id="ep-ea" type="checkbox">') + '</div><div class="row"><button class="btn" id="ep-gen">Generate and validate</button><button class="btn primary" id="ep-req">Request approval</button></div><div id="ep-out"></div></div>';
        $("#ep-out").insertAdjacentHTML("beforebegin", field("ep-cis", "Claim CIS deductions suffered (from the books)", '<input id="ep-cis" type="checkbox">'));
        var eps = function (req) { post("/rti/eps", { cis_suffered_from_ledger: $("#ep-cis").checked, tax_year: val("ep-ty"), tax_month: val("ep-m"), no_payment: val("ep-nf") ? [val("ep-nf"), val("ep-nt")] : null, employment_allowance: val("ep-ea") || null, request_approval: req }).then(function (x) { $("#ep-out").innerHTML = rtiResult(x); }).catch(fail("ep-out")); };
        on("ep-gen", "click", function () { eps(false); }); on("ep-req", "click", function () { eps(true); });
      }
      if (tab === "eyu") {
        t.innerHTML = '<div class="card"><h3>Correct an earlier tax year</h3><p class="muted">HMRC: mistakes in the current year are fixed on the next regular FPS; for tax years from 2020-21 send an additional FPS with the corrected year-to-date figures; for 2019-20 and earlier use an Earlier Year Update (EYU). One employee per line: employee id | taxable pay YTD | tax YTD | NI letter | gross for NICs YTD | employee NIC YTD | employer NIC YTD (leave a field blank to keep the reported figure).</p><div class="form-grid">' + field("ey-ty", "Tax year", inp("ey-ty", "2026-27")) + field("ey-lr", "Late reporting reason (optional, e.g. H)", inp("ey-lr", "")) + '</div>' + field("ey-lines", "Corrections", '<textarea id="ey-lines" rows="4"></textarea>') + '<div class="row"><button class="btn" id="ey-m">Which method?</button><button class="btn" id="ey-gen">Build and validate</button><button class="btn primary" id="ey-req">Request approval</button></div><div id="ey-out"></div></div>';
        var eyuLines = function () { return val("ey-lines").split("\n").filter(function (l) { return l.trim(); }).map(function (l) { var c = l.split("|").map(function (x) { return x.trim(); });
          var o = { employee_id: c[0], taxable_pay_ytd: c[1] || undefined, tax_ytd: c[2] || undefined, nic: {} }; if (c[3]) o.nic.letter = c[3]; if (c[4]) o.nic.gross_ytd = c[4]; if (c[5]) o.nic.ee_ytd = c[5]; if (c[6]) o.nic.er_ytd = c[6]; return o; }); };
        on("ey-m", "click", function () { post("/payroll/eyu", { tax_year: val("ey-ty"), method_only: true }).then(function (r) { $("#ey-out").innerHTML = '<div class="card"><strong>' + esc(r.method.method) + "</strong> (" + esc(r.method.status) + ") - " + esc(r.method.note) + "</div>"; }).catch(fail("ey-out")); });
        var eyuGo = function (req) { post("/payroll/eyu", { tax_year: val("ey-ty"), late_reason: val("ey-lr") || undefined, corrections: eyuLines(), request_approval: req }).then(function (x) { $("#ey-out").innerHTML = table(["Employee", "Changes"], x.diff.map(function (d) { return "<tr><td>" + esc(d.name || d.employee_id) + "</td><td>" + esc(JSON.stringify(d.changes)) + "</td></tr>"; })) + rtiResult(x); }).catch(fail("ey-out")); };
        on("ey-gen", "click", function () { eyuGo(false); }); on("ey-req", "click", function () { eyuGo(true); });
      }
      if (tab === "rates") {
        t.innerHTML = '<div class="card"><div class="toolbar">' + sel("rt-ty", ["2026-27", "2027-28"], "2027-28") + '<button class="btn" id="rt-go">Show</button></div><div id="rt-out"></div></div>' +
          '<div class="card section"><h3>Override a PENDING rate (approval required)</h3><p class="muted">Only for items marked PENDING. Give the value you have checked (for example from the Scottish Budget or HMRC\'s published table) and the source; a named approver must approve it, and the approval is used once, for one pay run. Values as JSON, e.g. {"nic.monthly.LEL": "577"} or {"scot_bands": [[3967, "0.19"], [12989, "0.20"], [null, "0.48"]]}.</p><div class="form-grid">' +
          field("ov-ty", "Tax year", inp("ov-ty", "2027-28")) + field("ov-vals", "Values (JSON)", '<textarea id="ov-vals" rows="3"></textarea>') + field("ov-why", "Reason and source checked", inp("ov-why", "")) + '</div><div class="toolbar section"><button class="btn primary" id="ov-req">Request approval</button></div><div id="ov-out"></div></div>';
        var showRates = function () { post("/payroll/rates", { tax_year: val("rt-ty") }).then(function (r) { $("#rt-out").innerHTML = (r.warnings.length ? '<div class="err">' + r.warnings.length + " item(s) are not final for " + esc(r.tax_year) + ". Check each client against HMRC Basic PAYE Tools before a live run.</div>" : '<div class="okmsg">All items confirmed.</div>') + table(["Item", "Value", "Status", "Source"], r.table.map(function (i) { return "<tr><td>" + esc(i.item) + '</td><td><code>' + esc(i.value == null ? "—" : JSON.stringify(i.value)) + '</code></td><td><span class="pill ' + (i.status === "PENDING" ? "bad" : i.status === "CONFIRMED" || i.status === "STATUTORY" ? "ok" : "warn") + '">' + esc(i.status) + "</span></td><td>" + esc(i.source) + "</td></tr>"; })); }).catch(fail("rt-out")); };
        on("rt-go", "click", showRates); showRates();
        on("ov-req", "click", function () { var v; try { v = JSON.parse(val("ov-vals") || "{}"); } catch (e) { return msg("ov-out", "Values must be JSON: " + e.message, false); } post("/payroll/override/request", { tax_year: val("ov-ty"), values: v, reason: val("ov-why") }).then(function (r) { $("#ov-out").innerHTML = '<div class="okmsg">Approval ' + esc(r.approval.approval_ref) + ' requested. Once approved, enter it on New pay run.</div>'; }).catch(fail("ov-out")); });
      }
      if (tab === "cis") {
        t.innerHTML = '<div class="card"><h3>CIS300 monthly return</h3><p class="muted">One subcontractor per line: Name or trading name | UTR | NINO (sole trader) or CRN | rate 0/20/30 | verification number (needed at 30%) | gross paid £ excl. VAT | materials £. Deductions are worked out for you. Return and statements are due by the 19th; payment by the 22nd.</p><div class="form-grid">' +
          field("ci-pe", "Tax month ending (the 5th)", inp("ci-pe", "", "date")) + field("ci-nil", "Nil return (no payments this month)", '<input id="ci-nil" type="checkbox">') + field("ci-inact", "Also request inactivity (no payments expected for 6 months)", '<input id="ci-inact" type="checkbox">') +
          field("ci-emp", "None of these subcontractors is an employee", '<input id="ci-emp" type="checkbox">') + field("ci-ver", "Every subcontractor has been verified (or paid within the last two tax years)", '<input id="ci-ver" type="checkbox">') +
          field("ci-subs", "Subcontractors", '<textarea id="ci-subs" rows="4" placeholder="Name | UTR | NINO or CRN | 20 | | 1000.00 | 200.00"></textarea>') +
          '</div><div class="toolbar section"><button class="btn" id="ci-gen">Generate and validate</button><button class="btn" id="ci-st">Save deduction statements</button><button class="btn primary" id="ci-req">Request approval</button></div><div id="ci-out"></div></div>' +
          '<div class="card section"><h3>Verify subcontractors (CISrequest)</h3><p class="muted">One per line: type (soletrader/partnership/trust/company) | name or trading name | UTR | NINO | CRN | partnership UTR. The details must match what the subcontractor registered with HMRC.</p>' +
          field("cv-subs", "Subcontractors to verify", '<textarea id="cv-subs" rows="3" placeholder="soletrader | Name | UTR | NINO | |"></textarea>') + '<div class="toolbar section"><button class="btn" id="cv-gen">Generate and validate</button><button class="btn primary" id="cv-req">Request approval</button></div><div id="cv-out"></div></div>';
        t.insertAdjacentHTML("beforeend", '<div class="card section"><h3>Post a CIS payment or receipt in the books</h3><p class="muted">Contractor: choose the subcontractor\'s bill - the deduction goes to 2150 CIS deductions owed and only the net amount leaves the bank. Subcontractor: choose your sales invoice - the deduction goes to 1175 CIS deductions suffered (a limited company reclaims it on the EPS). Amounts in £ excluding VAT.</p><div class="form-grid">' +
          field("cl-inv", "Invoice / bill id", inp("cl-inv", "", "number")) + field("cl-date", "Payment date", inp("cl-date", today(), "date")) + field("cl-gross", "Gross paid excl. VAT £", inp("cl-gross", "")) + field("cl-mat", "Materials £", inp("cl-mat", "0")) + field("cl-rate", "Rate", sel("cl-rate", ["20", "30", "0"], "20")) + field("cl-vn", "Verification number (30%)", inp("cl-vn", "")) + field("cl-utr", "Subcontractor UTR", inp("cl-utr", "")) + field("cl-src", "Source document", inp("cl-src", "03-purchases/")) +
          '</div><div class="toolbar section"><button class="btn primary" id="cl-go">Post</button><button class="btn" id="cl-month">Month summary (tax month of the date)</button><label><input id="ci-led" type="checkbox"> Build the CIS300 above from the books</label></div><div id="cl-out"></div></div>');
        on("cl-go", "click", function () { post("/cis/ledger/pay", { invoice_id: val("cl-inv"), date: val("cl-date"), gross: val("cl-gross"), materials: val("cl-mat"), rate: val("cl-rate"), verification_number: val("cl-vn") || undefined, utr: val("cl-utr") || undefined, source_document: val("cl-src") }).then(function (r) { $("#cl-out").innerHTML = '<div class="ok">Journal ' + r.journal_id + " (" + esc(r.side) + "): deduction " + pounds(r.deduction / 100) + ", cash " + pounds(r.cash / 100) + ", tax month to " + esc(r.tax_month_end) + "</div>"; }).catch(fail("cl-out")); });
        on("cl-month", "click", function () { var d = val("cl-date"), dt = new Date(d), e = new Date(dt.getFullYear(), dt.getMonth() + (dt.getDate() >= 6 ? 1 : 0), 5); var iso = e.getFullYear() + "-" + String(e.getMonth() + 1).padStart(2, "0") + "-05";
          post("/cis/ledger/month", { tax_month_end: iso }).then(function (m) { $("#cl-out").innerHTML = table(["Subcontractor", "Rate", "Gross", "Materials", "Deducted", "Payments"], m.rows.map(function (r) { return "<tr><td>" + esc(r.contact) + "</td><td>" + r.rate + '%</td><td class="n">' + pounds(r.gross / 100) + '</td><td class="n">' + pounds(r.materials / 100) + '</td><td class="n">' + pounds(r.deduction / 100) + "</td><td>" + r.payments + "</td></tr>"; })); }).catch(fail("cl-out")); });
        var cisLines = function (id) { return val(id).split("\n").map(function (l) { return l.split("|").map(function (x) { return x.trim(); }); }).filter(function (a) { return a.join(""); }); };
        var who = function (nm) { var p = nm.split(" "); return p.length > 1 && !/ltd|limited|llp|&/i.test(nm) ? { forename: p[0], surname: p.slice(1).join(" ") } : { trading_name: nm }; };
        var subs = function () { return cisLines("ci-subs").map(function (a) { var o = Object.assign(who(a[0]), { utr: a[1], rate: Number(a[3] || 20), verification_number: a[4] || undefined, gross: a[5] || "0", materials: a[6] || "0" }); if (/^[A-Z]{2}\d{6}[A-D]$/i.test(a[2] || "")) o.nino = a[2]; else if (a[2]) o.crn = a[2]; return o; }); };
        var c3 = function (req) { post("/cis/cis300", { from_ledger: $("#ci-led") && $("#ci-led").checked, period_end: val("ci-pe"), nil: val("ci-nil"), subcontractors: val("ci-nil") ? [] : subs(), declarations: { employment_status: val("ci-emp"), verification: val("ci-ver"), inactivity: val("ci-inact") }, request_approval: req }).then(function (x) {
          $("#ci-out").innerHTML = rtiResult(x) + (x.rows && x.rows.length ? table(["Subcontractor", "Rate", "Gross", "Materials", "Deducted"], x.rows.map(function (r) { return "<tr><td>" + esc(r.trading_name || (r.forename + " " + r.surname)) + "</td><td>" + r.rate + '%</td><td class="n">' + pounds(r.gross / 100) + '</td><td class="n">' + pounds(r.materials / 100) + '</td><td class="n">' + pounds(r.deducted / 100) + "</td></tr>"; })) : "") + '<div class="note">' + x.unverified.map(esc).join("<br>") + "</div>"; }).catch(fail("ci-out")); };
        on("ci-gen", "click", function () { c3(false); }); on("ci-req", "click", function () { c3(true); });
        on("ci-st", "click", function () { post("/cis/statements", { period_end: val("ci-pe"), subcontractors: subs() }).then(function (x) { $("#ci-out").innerHTML = '<div class="okmsg">Saved ' + x.saved.map(esc).join(", ") + " — give each subcontractor theirs by " + esc(x.due_by) + ".</div>"; }).catch(fail("ci-out")); });
        var cv = function (req) { post("/cis/verify", { subcontractors: cisLines("cv-subs").map(function (a) { var o = Object.assign(who(a[1] || ""), { type: a[0] || "soletrader", utr: a[2], nino: a[3] || undefined, crn: a[4] || undefined }); if (a[5]) o.partnership = { utr: a[5] }; return o; }), request_approval: req }).then(function (x) { $("#cv-out").innerHTML = rtiResult(x); }).catch(fail("cv-out")); };
        on("cv-gen", "click", function () { cv(false); }); on("cv-req", "click", function () { cv(true); });
      }
      if (tab === "p11d") {
        t.innerHTML = '<div class="card"><h3>P11D and P11D(b)</h3><p class="muted">From 6 April 2027 company cars and fuel, vans and fuel, and medical insurance must be payrolled (reported on the FPS) and are left off the P11D and P11D(b). 2026/27 is the last year these go on a P11D. Amounts in £. Sections: A assets transferred, B payments, C vouchers, D accommodation, E mileage, F cars (cars: [...]), G vans, H loans, I medical, J relocation, K services, L assets available, M other (class1a / non_class1a), N expenses.</p><div class="form-grid">' +
          field("pd-ty", "Tax year", sel("pd-ty", ["2026-27", "2025-26", "2027-28"], "2026-27")) + field("pd-pay", "Sections already payrolled (letters, comma separated)", inp("pd-pay", "")) +
          field("pd-emps", "Employees (JSON list)", '<textarea id="pd-emps" rows="8" placeholder=\'[{"forename": "", "surname": "", "nino": "", "director": true, "sections": {"I": {"cost": "0.00", "made_good": "0.00", "cash_equivalent": "0.00"}}}]\'></textarea>') +
          '</div><div class="toolbar section"><button class="btn" id="pd-gen">Generate and validate</button><button class="btn primary" id="pd-req">Request approval</button></div><div id="pd-out"></div></div>';
        var pd = function (req) { var emps; try { emps = JSON.parse(val("pd-emps") || "[]"); } catch (e) { return msg("pd-out", "Employees must be valid JSON: " + e.message, false); }
          post("/p11d/prepare", { tax_year: val("pd-ty"), payrolled: val("pd-pay").split(/[ ,]+/).filter(Boolean), employees: emps, request_approval: req }).then(function (x) { var s = x.summary;
            $("#pd-out").innerHTML = rtiResult(x) + table(["Item", "Value"], [["Tax year", s.tax_year], ["Schema", s.schema], ["P11Ds", s.p11d_count], ["Total benefit for Class 1A", pounds((s.adjusted_total != null ? s.adjusted_total : s.total_benefit) / 100)], ["Class 1A rate", s.class1a_rate + "% (" + s.class1a_rate_status + ")"], ["Class 1A payable", pounds(s.nic_payable / 100)], ["File by", s.filing_due], ["Pay by (electronic)", s.payment_due]].map(function (r) { return "<tr><td>" + esc(r[0]) + "</td><td>" + esc(r[1]) + "</td></tr>"; })) + (s.notes.length ? '<div class="note">' + s.notes.map(esc).join("<br>") + "</div>" : "") + '<div class="note">' + x.unverified.map(esc).join("<br>") + "</div>"; }).catch(fail("pd-out")); };
        on("pd-gen", "click", function () { pd(false); }); on("pd-req", "click", function () { pd(true); });
      }
    });
  };

  // ---------- Filings ----------
  routes.filings = function () {
    return shell("Filings (HMRC / Companies House)", "iXBRL accounts tagged with the FRC 2026 taxonomy, corporation tax computation, Companies House software filing (test gateway by default) and company lookup.", true).then(function (b) {
      if (!b) return;
      var s = b.settings || {}, fy = s.fy_start || today().slice(0, 4) + "-01-01";
      var end = new Date(fy); end.setFullYear(end.getFullYear() + 1); end.setDate(end.getDate() - 1);
      $("#pg").innerHTML = '<div class="card"><h3>Year-end accounts (iXBRL)</h3><div class="form-grid">' + field("x-from", "Period from", inp("x-from", fy, "date")) + field("x-to", "Period to", inp("x-to", F.iso(end), "date")) + field("x-appr", "Date approved by the board", inp("x-appr", "", "date")) + field("x-dirs", "Directors (comma separated)", inp("x-dirs", s.directors || "")) + field("x-emp", "Average employees", inp("x-emp", "", "number")) + field("x-act", "Principal activity", inp("x-act", s.principal_activity || "")) + field("x-ca", "Capital allowances £ (CT note)", inp("x-ca", "0")) + field("x-pl", "Include profit and loss", '<input id="x-pl" type="checkbox" checked>') + field("x-arelle", "Also run Arelle (if installed)", '<input id="x-arelle" type="checkbox">') +
        '</div><div class="toolbar section"><button class="btn" id="x-prev">Preview</button><button class="btn" id="x-val">Validate</button><button class="btn" id="x-save">Save to archive (10-year-end)</button><button class="btn primary" id="x-ch">Companies House: prepare for approval</button></div><div id="x-msg"></div></div>' +
        '<div class="card section"><h3>Corporation Tax return (CT600 v3 + tagged computation)</h3><p class="muted">Uses the period, approval date, directors and capital allowances above. The CT600 XML (schema v1.994), the iXBRL computation (HMRC CT computational taxonomy) and the iXBRL accounts are built together; it goes to HMRC\'s External Test Service unless Test in Live is ticked. A named approver must approve before anything is sent.</p><div class="form-grid">' + field("ct-utr", "Corporation Tax UTR (10 digits)", inp("ct-utr", s.utr || "")) + field("ct-assoc", "Associated companies", inp("ct-assoc", "0", "number")) + field("ct-loss", "Trading losses brought forward £", inp("ct-loss", "0")) + field("ct-exd", "Exempt distributions received £", inp("ct-exd", "0")) + field("ct-dname", "Declaration: name of signatory", inp("ct-dname", "")) + field("ct-dstat", "Declaration: status (e.g. Director)", inp("ct-dstat", "Director")) + field("ct-til", "Test in Live (needs HMRC_CT_TEST_IN_LIVE=1)", '<input id="ct-til" type="checkbox">') + field("ct-arelle", "Also run Arelle on the computation", '<input id="ct-arelle" type="checkbox">') + '</div><div class="toolbar section"><button class="btn" id="ct-gen">Prepare and validate</button><button class="btn" id="ct-view">View computation</button><button class="btn primary" id="ct-req">Request approval</button></div><div id="ct-msg"></div></div>' +
        '<div class="card section"><h3>Confirmation statement (CS01, with or without changes)</h3><p class="muted">Leave a change blank if nothing changed. Since 18 Nov 2026 every individual director must have verified their identity with Companies House before a confirmation statement is accepted; list directors with their Companies House personal code to file the confirmation and verification statement.</p><div class="form-grid">' + field("cs-date", "Review (made-up) date", inp("cs-date", "", "date")) + field("cs-email", "Registered email address (change)", inp("cs-email", "")) + field("cs-sic", "SIC codes (up to 4, comma separated)", inp("cs-sic", "")) + field("cs-class", "Share class", inp("cs-class", "ORDINARY")) + field("cs-cur", "Currency", inp("cs-cur", "GBP")) + field("cs-num", "Number of shares in issue (capital change)", inp("cs-num", "")) + field("cs-nom", "Aggregate nominal value", inp("cs-nom", "")) + field("cs-unpaid", "Total amount unpaid", inp("cs-unpaid", "0")) + field("cs-pp", "Prescribed particulars (rights)", inp("cs-pp", "")) + field("cs-holders", "Shareholders: one per line - Surname | Forename | shares held | transferred | transfer date", '<textarea id="cs-holders" rows="3" placeholder="SMITH | JO | 100"></textarea>') + field("cs-dirs", "Directors: one per line - Forename | Surname | date of birth | personal code", '<textarea id="cs-dirs" rows="3" placeholder="JO | SMITH | 1980-01-31 | 11-character code"></textarea>') + field("cs-pscs", "PSCs (identity check only): Surname | date of birth | personal code | director? (y/n)", '<textarea id="cs-pscs" rows="3" placeholder="SMITH | 1980-01-31 |  | y"></textarea>') + '</div><div class="toolbar section"><button class="btn" id="cs-gen">Generate and validate</button><button class="btn primary" id="cs-req">Request approval</button></div><div id="cs-msg"></div></div>' +
        '<div class="card section"><h3>Change of registered office (AD01)</h3><div class="form-grid">' + field("ad-premise", "Building name/number", inp("ad-premise", "")) + field("ad-street", "Street", inp("ad-street", "")) + field("ad-town", "Post town", inp("ad-town", "")) + field("ad-county", "County", inp("ad-county", "")) + field("ad-pc", "Postcode", inp("ad-pc", "")) + field("ad-country", "Country", sel("ad-country", [["GB-ENG", "England"], ["GB-WLS", "Wales"], ["GB-SCT", "Scotland"], ["GB-NIR", "Northern Ireland"], ["GBR", "United Kingdom"]], "GB-ENG")) + '</div><p class="muted">Filing confirms the new address is an appropriate address (deliveries reach someone acting for the company and acknowledgement can be recorded).</p><div class="toolbar section"><button class="btn" id="ad-gen">Generate and validate</button><button class="btn primary" id="ad-req">Request approval</button></div><div id="ad-msg"></div></div>' +
        '<div class="card section"><h3>People with significant control (PSC01 / PSC07 / verification details)</h3><div class="form-grid">' + field("psc-act", "Filing", sel("psc-act", [["psc01", "PSC01 - new individual PSC"], ["psc07", "PSC07 - individual ceased"], ["pscverify", "Provide PSC identity verification details"]], "psc01")) + field("psc-fn", "Forename", inp("psc-fn", "")) + field("psc-sn", "Surname", inp("psc-sn", "")) + field("psc-dob", "Date of birth", inp("psc-dob", "", "date")) + field("psc-nat", "Nationality", inp("psc-nat", "")) + field("psc-res", "Country of residence", inp("psc-res", "")) + field("psc-noc", "Natures of control (codes, comma separated)", inp("psc-noc", "OWNERSHIPOFSHARES_75TO100PERCENT")) + field("psc-code", "Companies House personal code", inp("psc-code", "")) + field("psc-date", "Date became / ceased to be a PSC", inp("psc-date", "", "date")) + field("psc-ra", "Usual residential address: premise | post town | postcode (blank = same as service address)", inp("psc-ra", "")) + '</div><p class="muted">Service address is the registered office. A new PSC can give the personal code now or within 14 days.</p><div class="toolbar section"><button class="btn" id="psc-gen">Generate and validate</button><button class="btn primary" id="psc-req">Request approval</button></div><div id="psc-msg"></div></div>' +
        '<div class="card section"><h3>Companies House lookup</h3><div class="toolbar">' + inp("ch-num", s.company_number || "") + '<button class="btn" id="ch-go">Look up profile and filing history</button></div><div id="ch-msg"></div></div>';
      function q() { return { from: val("x-from"), to: val("x-to"), approval_date: val("x-appr"), directors: val("x-dirs"), average_employees: val("x-emp"), principal_activity: val("x-act"), capital_allowances: val("x-ca") || 0, include_pl: val("x-pl") ? "1" : "0" }; }
      function qs(o) { return Object.keys(o).map(function (k) { return k + "=" + encodeURIComponent(o[k]); }).join("&"); }
      function showVal(v) { return '<div class="' + (v.ok ? "okmsg" : "err") + '">' + (v.ok ? "Structure valid (" + v.facts + " facts, " + v.contexts + " contexts)" : esc(v.errors.join("; "))) + "</div>" + (v.arelle ? '<div class="' + (v.arelle.ok ? "okmsg" : "err") + '">Arelle: ' + esc(v.arelle.available ? (v.arelle.ok ? "no errors" : v.arelle.messages.join(" | ")) : v.arelle.message) + "</div>" : "") + '<div class="note">' + v.limits.map(esc).join("<br>") + "</div>"; }
      on("x-prev", "click", function () { window.open(base() + "/ixbrl/preview?" + qs(q()), "_blank", "noopener"); });
      on("x-val", "click", function () { post("/ixbrl/validate", Object.assign(q(), { arelle: val("x-arelle") })).then(function (v) { $("#x-msg").innerHTML = showVal(v); }).catch(fail("x-msg")); });
      on("x-save", "click", function () { post("/ixbrl/save", q()).then(function (r) { $("#x-msg").innerHTML = '<div class="okmsg">Saved ' + esc(r.path) + "</div>" + showVal(r.validation); }).catch(fail("x-msg")); });
      on("x-ch", "click", function () { post("/ch/accounts", Object.assign(q(), { request_approval: true })).then(function (r) { $("#x-msg").innerHTML = '<div class="okmsg">Approval ' + esc(r.approval.approval_ref) + ' requested — the directors approve, then submit from <a href="#/approvals">Approvals</a>. ' + esc(r.validation.notes.join(" ")) + "</div>" + pre(r.xml.slice(0, 4000) + "…"); }).catch(fail("x-msg")); });
      function lines(id) { return val(id).split("\n").map(function (l) { return l.split("|").map(function (x) { return x.trim(); }); }).filter(function (a) { return a.join(""); }); }
      function chShow(el, r) { var iv = r.identity_verification; $("#" + el).innerHTML = '<div class="' + (r.validation.ok ? "okmsg" : "err") + '">' + esc(r.validation.ok ? r.validation.notes.join(" ") : r.validation.errors.join("; ")) + "</div>" + (iv ? (iv.blockers.length ? '<div class="err">' + iv.blockers.map(esc).join("<br>") + "</div>" : "") + (iv.warnings.length ? '<div class="note">' + iv.warnings.map(esc).join("<br>") + "</div>" : "") + '<div class="muted">' + iv.notes.map(esc).join(" ") + "</div>" : "") + (r.approval ? '<div class="okmsg">Approval ' + esc(r.approval.approval_ref) + ' requested — approve, then submit from <a href="#/approvals">Approvals</a>.</div>' : "") + pre(r.xml); }
      var cs = function (req) {
        var ch = {}; if (val("cs-sic")) ch.sic_codes = val("cs-sic").split(/[ ,]+/).filter(Boolean);
        if (val("cs-num")) ch.statement_of_capital = [{ currency: val("cs-cur") || "GBP", total_unpaid: val("cs-unpaid") || 0, shares: [{ share_class: val("cs-class"), prescribed_particulars: val("cs-pp"), num_shares: val("cs-num"), aggregate_nominal: val("cs-nom") }] }];
        var hs = lines("cs-holders"); if (hs.length) ch.shareholdings = hs.map(function (a) { var h = { share_class: val("cs-class"), number_held: a[2] || "0", shareholders: [{ surname: a[0], forename: a[1] || undefined }] }; if (a[3]) h.transfers = [{ number: a[3], date: a[4] }]; return h; });
        var dirs = lines("cs-dirs").map(function (a) { return { forename: a[0], surname: a[1], dob: a[2], personal_code: a[3] || "" }; });
        var pscs = lines("cs-pscs").map(function (a) { return { surname: a[0], dob: a[1], personal_code: a[2] || "", is_director: /^y/i.test(a[3] || "") }; });
        post("/ch/cs01", { review_date: val("cs-date"), registered_email: val("cs-email") || null, changes: ch, directors: dirs.filter(function (d) { return d.personal_code; }), officers: dirs, pscs: pscs, request_approval: req }).then(function (r) { chShow("cs-msg", r); }).catch(fail("cs-msg"));
      };
      var ad = function (req) { post("/ch/ad01", { address: { premise: val("ad-premise"), street: val("ad-street"), post_town: val("ad-town"), county: val("ad-county"), postcode: val("ad-pc"), country: val("ad-country") }, request_approval: req }).then(function (r) { chShow("ad-msg", r); }).catch(fail("ad-msg")); };
      var psc = function (req) { var ra = val("psc-ra").split("|").map(function (x) { return x.trim(); }); var p = { forename: val("psc-fn"), surname: val("psc-sn"), dob: val("psc-dob"), nationality: val("psc-nat"), country_of_residence: val("psc-res"), natures_of_control: val("psc-noc").split(/[ ,]+/).filter(Boolean), personal_code: val("psc-code") }; if (ra[0]) p.residential_address = { premise: ra[0], post_town: ra[1], postcode: ra[2], country: "GB-ENG" }; var a = val("psc-act"); post("/ch/" + a, { psc: p, notification_date: val("psc-date") || undefined, cessation_date: val("psc-date") || undefined, request_approval: req }).then(function (r) { chShow("psc-msg", r); }).catch(fail("psc-msg")); };
      var ctq = function (req) { return Object.assign(q(), { utr: val("ct-utr"), associates: val("ct-assoc") || 0, losses_bf: val("ct-loss") || 0, exempt_distributions: val("ct-exd") || 0, declarant_name: val("ct-dname"), declarant_status: val("ct-dstat"), til: val("ct-til"), arelle: val("ct-arelle"), request_approval: req }); };
      var ctShow = function (r) { var f = r.figures || {}, v = r.validation || {}, cv = r.computation_validation || {}, av = r.accounts_validation || {};
        return '<div class="' + (v.ok ? "okmsg" : "err") + '">CT600: ' + esc(v.ok ? (v.notes || []).join(" ") : (v.errors || []).join("; ")) + '</div><div class="' + (cv.ok ? "okmsg" : "err") + '">Computation (' + esc(cv.taxonomy || "") + "): " + esc(cv.ok ? cv.facts + " facts" : (cv.errors || []).join("; ")) + '</div><div class="' + (av.ok ? "okmsg" : "err") + '">Accounts iXBRL: ' + esc(av.ok ? av.facts + " facts" : (av.errors || []).join("; ")) + "</div>" +
          (r.computation_arelle ? '<div class="' + (r.computation_arelle.ok ? "okmsg" : "err") + '">Arelle: ' + esc(r.computation_arelle.available ? (r.computation_arelle.ok ? "no errors" : r.computation_arelle.messages.join(" | ")) : r.computation_arelle.message) + "</div>" : "") +
          (r.approval ? '<div class="okmsg">Approval ' + esc(r.approval.approval_ref) + ' requested — approve and submit from <a href="#/approvals">Approvals</a>.</div>' : "") +
          table(["Box", "Item", "£"], [["145", "Turnover", f.turnover], ["155", "Trading profits", f.trading_profits], ["160", "Losses brought forward", f.losses_bf_used], ["315", "Profits chargeable", f.chargeable_profits], ["430", "Corporation tax", f.corporation_tax], ["435", "Marginal relief", f.marginal_relief], ["440", "CT chargeable", f.net_ct_chargeable], ["525", "Tax payable", f.tax_payable]].map(function (x) { return "<tr><td>" + x[0] + "</td><td>" + x[1] + '</td><td class="n">' + esc(x[2]) + "</td></tr>"; })) +
          '<div class="note">' + (r.unverified || []).map(esc).join("<br>") + "</div>"; };
      on("ct-gen", "click", function () { post("/ct600/prepare", ctq(false)).then(function (r) { $("#ct-msg").innerHTML = ctShow(r); }).catch(fail("ct-msg")); });
      on("ct-req", "click", function () { post("/ct600/prepare", ctq(true)).then(function (r) { $("#ct-msg").innerHTML = ctShow(r); }).catch(fail("ct-msg")); });
      on("ct-view", "click", function () { post("/ct600/prepare", ctq(false)).then(function (r) { var w = window.open("", "_blank", "noopener"); if (w) { w.document.open(); w.document.write(r.computation_xhtml); w.document.close(); } }).catch(fail("ct-msg")); });
      on("cs-gen", "click", function () { cs(false); }); on("cs-req", "click", function () { cs(true); }); on("ad-gen", "click", function () { ad(false); }); on("ad-req", "click", function () { ad(true); }); on("psc-gen", "click", function () { psc(false); }); on("psc-req", "click", function () { psc(true); });
      on("ch-go", "click", function () { post("/ch/lookup", { number: val("ch-num") }).then(function (r) { var p = r.profile || {}; $("#ch-msg").innerHTML = "<p><strong>" + esc(p.company_name) + "</strong> · " + esc(p.company_status) + " · incorporated " + esc(p.date_of_creation) + " · accounts next due " + esc(p.accounts && p.accounts.next_due) + " · confirmation statement next due " + esc(p.confirmation_statement && p.confirmation_statement.next_due) + "</p>" + table(["Date", "Type", "Description"], ((r.filing_history || {}).items || []).map(function (i) { return "<tr><td>" + esc(i.date) + "</td><td>" + esc(i.type) + "</td><td>" + esc(i.description) + "</td></tr>"; })); }).catch(fail("ch-msg")); });
    });
  };

  // ---------- Approvals ----------
  var SUBMIT = { "HMRC VAT return": "/hmrc/vat/submit", "HMRC ITSA cumulative update": "/hmrc/itsa/submit", "HMRC RTI FPS": "/rti/submit", "HMRC RTI EPS": "/rti/submit", "Companies House accounts": "/ch/submit", "Companies House confirmation statement (CS01)": "/ch/submit", "HMRC CT600": "/ct600/submit",
    "Companies House registered office change (AD01)": "/ch/submit", "Companies House PSC notification (PSC01)": "/ch/submit", "Companies House PSC cessation (PSC07)": "/ch/submit",
    "Companies House PSC verification statement": "/ch/submit", "HMRC CIS300 monthly return": "/cis/submit", "HMRC CIS verification request": "/cis/submit", "HMRC P11D and P11D(b)": "/p11d/submit" };
  routes.approvals = function () {
    return shell("Approvals", "Nothing is sent to HMRC or Companies House until a named person approves the exact file here. Every request, decision and submission is written to archive/&lt;client&gt;/approval-log.csv.", true).then(function (b) {
      if (!b) return;
      return get("/approvals").then(function (list) {
        $("#pg").innerHTML = table(["Ref", "Requested", "Item", "Description", "Status", "Approver", ""], list.map(function (a) {
          var status = a.executed_at ? '<span class="pill ok">submitted</span>' : a.decision === "approved" ? '<span class="pill ok">approved</span>' : a.decision === "rejected" ? '<span class="pill bad">rejected</span>' : '<span class="pill warn">awaiting approval</span>';
          return "<tr><td>" + esc(a.approval_ref) + "</td><td>" + esc(a.requested_at) + '<br><span class="muted">' + esc(a.requested_by) + "</span></td><td>" + esc(a.item_type) + "</td><td>" + esc(a.description) + "</td><td>" + status + "</td><td>" + esc(a.approver_name || "") + (a.approver_role ? " (" + esc(a.approver_role) + ")" : "") + '<br><span class="muted">' + esc(a.decided_at || "") + '</span></td><td><button class="btn" data-ap="' + esc(a.approval_ref) + '">Open</button></td></tr>';
        }));
        $$("button[data-ap]").forEach(function (bt) { bt.addEventListener("click", function () { approvalDialog(bt.getAttribute("data-ap")); }); });
      });
    });
  };
  function approvalDialog(ref) {
    get("/approvals/" + encodeURIComponent(ref) + "/payload").then(function (r) {
      var a = r.approval, html = "<h2>" + esc(a.approval_ref) + " · " + esc(a.item_type) + "</h2><p>" + esc(a.description) + '</p><p class="muted">Payload ' + esc(a.payload_path) + " · sha256 " + esc(a.payload_sha256) + "</p>" + pre(r.payload.slice(0, 20000));
      if (a.decision === "pending") html += '<h3>Decision</h3><p class="muted">Approve only after the client / directors have reviewed exactly this file. Name, role, method and time are recorded.</p><div class="form-grid">' + field("ad-name", "Approver full name", inp("ad-name", "")) + field("ad-role", "Role", sel("ad-role", ["Director", "Client (sole trader)", "Partner", "Responsible accountant"], "Director")) + field("ad-method", "How approval was given", sel("ad-method", ["Folionyx UI", "in person", "video call", "email", "signed document", "phone (confirmed in writing)"], "Folionyx UI")) + field("ad-ev", "Evidence path (optional)", inp("ad-ev", "")) + field("ad-cond", "Conditions (optional)", inp("ad-cond", "")) + '</div><div class="row"><button class="btn danger" id="ad-rej">Reject</button><button class="btn primary" id="ad-ok">Approve</button></div>';
      else if (a.decision === "approved" && !a.executed_at && a.item_type === "Payroll run with PENDING rates (override)") html += '<div class="okmsg">Approved by ' + esc(a.approver_name) + ". Use reference " + esc(a.approval_ref) + " on Payroll → New pay run; it can be used once.</div>";
      else if (a.decision === "approved" && !a.executed_at && !SUBMIT[a.item_type]) html += '<div class="okmsg">Approved by ' + esc(a.approver_name) + " (" + esc(a.approver_role) + ") on " + esc(a.decided_at) + ". Folionyx has no electronic route for this item: a person acts on it (e.g. sends the reminder, makes the claim or registration on the official portal) and records the outcome on the page it came from.</div>";
      else if (a.decision === "approved" && !a.executed_at) html += "<h3>Submit</h3><p>Approved by " + esc(a.approver_name) + " (" + esc(a.approver_role) + ") on " + esc(a.decided_at) + '.</p><label><input type="checkbox" id="ad-confirm"> I confirm this approved file should be sent now' + (a.item_type === "HMRC VAT return" ? ". The client has made the legal declaration that the information is true and complete." : ".") + '</label><div class="row"><button class="btn primary" id="ad-send">Submit</button></div>';
      else if (a.executed_at) html += '<div class="okmsg">Submitted ' + esc(a.executed_at) + " by " + esc(a.executed_by) + " · reference " + esc(a.submission_ref || "") + "</div>";
      openModal(html + '<div id="ad-msg"></div>');
      var decide = function (d) { post("/approvals/decide", { ref: ref, decision: d, approver_name: val("ad-name"), approver_role: val("ad-role"), method: val("ad-method"), evidence_path: val("ad-ev") || null, conditions: val("ad-cond") || null }).then(function () { F.closeModal(); F.route(); }).catch(fail("ad-msg")); };
      on("ad-ok", "click", function () { decide("approved"); }); on("ad-rej", "click", function () { decide("rejected"); });
      on("ad-send", "click", function () {
        if (!val("ad-confirm")) return msg("ad-msg", "Tick the confirmation first.", false);
        var meta = {}; try { meta = JSON.parse((a.description.match(/\((\{.*\})\)$/) || [])[1] || "{}"); } catch (e) { meta = {}; }
        post(SUBMIT[a.item_type], { ref: ref, client_info: clientInfo(), nino: meta.nino, business_id: meta.business_id, tax_year: meta.tax_year }).then(function (x) { $("#ad-msg").innerHTML = pre(x); }).catch(fail("ad-msg"));
      });
    }).catch(fail("pg-msg"));
  }

  window.FolionyxEngine = { shell: shell, get: get, post: post, field: field, inp: inp, sel: sel, table: table, tabs: tabs, bindTabs: bindTabs, val: val, on: on, msg: msg, fail: fail, money: money, pounds: pounds, pre: pre, slug: slug, who: who, today: today, openModal: openModal, $: $, $$: $$ };
  F.route();
})();
