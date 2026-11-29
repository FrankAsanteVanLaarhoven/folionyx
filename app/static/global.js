/* Folionyx global pages: Jurisdiction (entity), Obligations & risk, Company secretary, Refunds, VAT registration,
   Tax savings, News. Vanilla JS, no inline handlers (CSP). Nothing here sends, files or claims anything:
   reminders are drafts, claims and registrations become approval requests. */
(function () {
  "use strict";
  var F = window.Folionyx, E = window.FolionyxEngine;
  if (!F || !E) return;
  var esc = F.esc, api = F.api, routes = F.routes;
  var shell = E.shell, get = E.get, post = E.post, field = E.field, inp = E.inp, sel = E.sel, table = E.table, tabs = E.tabs,
      bindTabs = E.bindTabs, val = E.val, on = E.on, msg = E.msg, fail = E.fail, money = E.money, pre = E.pre, $ = E.$, $$ = E.$$;
  var packsCache = null;
  function packs() { return packsCache ? Promise.resolve(packsCache) : api("/api/packs").then(function (p) { packsCache = p; return p; }); }
  function chip(s) { var c = { CONFIRMED: "ok", STATUTORY: "ok", ANNOUNCED: "warn", DERIVED: "warn", PROPOSED: "warn", PENDING: "bad" }[s] || ""; return '<span class="chip ' + c + '">' + esc(s || "") + "</span>"; }
  function band(b) { return '<span class="chip ' + ({ critical: "bad", high: "bad", medium: "warn", low: "ok" }[b] || "") + '">' + esc(b) + "</span>"; }

  // ---------- entity form (shared with the new-client dialog) ----------
  function entityForm(el, e) {
    e = e || {};
    return packs().then(function (P) {
      var countries = P.countries.filter(function (c) { return c.entity_types && c.entity_types.length; });
      el.innerHTML = '<div class="form-grid">' +
        field("en-country", "Country", sel("en-country", [["", "Choose…"]].concat(countries.map(function (c) { return [c.code, c.code + " — " + c.name + (c.level === "FULL" ? " (full pack)" : " (data pack)")]; })), e.country || "")) +
        '<div id="en-dyn" style="display:contents"></div>' +
        field("en-tier", "Size tier", sel("en-tier", [["auto", "Work it out from the figures below"]].concat(P.tiers.map(function (t) { return [t, t]; })), e.size_tier || "auto")) +
        field("en-ye", "Year end (MM-DD)", inp("en-ye", e.year_end || "", "text", ' placeholder="03-31"')) +
        field("en-inc", "Incorporated", inp("en-inc", e.incorporated || "", "date")) +
        field("en-role", "Group", sel("en-role", [["standalone", "Standalone"], ["parent", "Parent (consolidation)"], ["subsidiary", "Subsidiary"]], (e.group || {}).role || "standalone")) +
        field("en-parent", "Parent company (if subsidiary)", inp("en-parent", (e.group || {}).parent || "")) +
        field("en-turn", "Turnover (local currency, optional)", inp("en-turn", (e.metrics || {}).turnover || "", "number")) +
        field("en-bs", "Balance sheet total (optional)", inp("en-bs", (e.metrics || {}).balance_sheet || "", "number")) +
        field("en-emp", "Average employees (optional)", inp("en-emp", (e.metrics || {}).employees || "", "number")) +
        field("en-stag", "UK VAT stagger (1: Mar/Jun/Sep/Dec, 2: Jan/Apr/Jul/Oct, 3: Feb/May/Aug/Nov)", sel("en-stag", [["", "n/a"], ["1", "1"], ["2", "2"], ["3", "3"]], e.vat_stagger || "")) +
        field("en-filer", "US SEC filer status (listed only)", sel("en-filer", [["", "n/a"], ["large_accelerated", "Large accelerated"], ["accelerated", "Accelerated"], ["non_accelerated", "Non-accelerated"]], e.filer_status || "")) +
        field("en-cs01", "UK confirmation statement review date (MM-DD, optional)", inp("en-cs01", e.cs01_review_date || "")) +
        "</div><div>" + P.flags.map(function (f) { return '<label style="margin-right:14px"><input type="checkbox" id="en-f-' + f + '"' + ((e.flags || {})[f] ? " checked" : "") + "> " + f.replace(/_/g, " ") + "</label>"; }).join("") +
        '<label><input type="checkbox" id="en-listed"' + (e.listed ? " checked" : "") + "> listed</label></div>";
      function dyn() {
        var c = countries.find(function (x) { return x.code === val("en-country"); });
        $("#en-dyn").innerHTML = c ? field("en-sub", "State / province", sel("en-sub", [["", "Federal / national only"]].concat((c.subdivisions || []).map(function (s) { return [s.code, s.name]; })), e.subdivision || "")) +
          field("en-lf", "Legal form", sel("en-lf", c.entity_types.map(function (t) { return [t.id, t.name]; }), e.legal_form || "")) : "";
      }
      on("en-country", "change", dyn); dyn();
    });
  }
  function readEntity() {
    if (!val("en-country")) return null;
    var flags = {}; (packsCache ? packsCache.flags : []).forEach(function (f) { flags[f] = val("en-f-" + f); });
    var m = {}; if (val("en-turn")) m.turnover = val("en-turn"); if (val("en-bs")) m.balance_sheet = val("en-bs"); if (val("en-emp")) m.employees = val("en-emp");
    var e = { country: val("en-country"), subdivision: val("en-sub") || null, legal_form: val("en-lf"), size_tier: val("en-tier"), listed: val("en-listed"),
              group: { role: val("en-role"), parent: val("en-parent") || null }, year_end: val("en-ye") || null, incorporated: val("en-inc") || null, flags: flags, metrics: m };
    if (val("en-stag")) e.vat_stagger = Number(val("en-stag"));
    if (val("en-filer")) e.filer_status = val("en-filer");
    if (val("en-cs01")) e.cs01_review_date = val("en-cs01");
    return e;
  }
  window.FolionyxGlobal = { entityForm: entityForm, readEntity: readEntity };

  // ---------- Jurisdiction ----------
  routes.profile = function () {
    return shell("Jurisdiction", "Country, legal form, size tier and group: the client's obligations, tax rules and registers come from this jurisdiction pack.", false).then(function (b) {
      if (b === null) return;
      return get("/entity").then(function (r) {
        var s = r.summary, e = r.entity;
        var html = '<div class="card"><h2>Entity</h2>' + (e ? '<p>' + esc(e.legal_form_name) + " · " + esc(e.country) + (e.subdivision ? " / " + esc(e.subdivision) : "") + " · size " + esc(e.size_tier) + (e.listed ? " · listed" : "") + " · group " + esc(e.group.role) + " · pack level " + esc(e.pack_level) + "</p>" +
          (e.size_classification ? '<p class="muted">Size: ' + esc(e.size_classification.basis || "") + "</p>" : "") : '<p class="muted">Not set yet. Choose the country and legal form below.</p>') +
          '<div id="en-form"></div><div class="row"><button class="btn primary" id="en-save">Save jurisdiction</button></div><div id="en-msg"></div></div>';
        if (s) html += '<div class="card"><h2>' + esc(s.name) + " pack</h2><p>" + Object.keys(s.counts).map(function (k) { return chip(k) + " " + s.counts[k]; }).join(" &nbsp; ") + "</p><p>Obligations in pack: " + s.obligations + "</p>" +
          (s.pending && s.pending.length ? "<h3>PENDING (not yet verified)</h3><ul>" + s.pending.map(function (p) { return "<li>" + esc(p) + "</li>"; }).join("") + "</ul>" : "") + "</div>";
        $("#pg").innerHTML = html;
        entityForm($("#en-form"), e);
        on("en-save", "click", function () { var x = readEntity(); if (!x) return msg("en-msg", "Choose a country", false); post("/entity", { entity: x }).then(function () { F.route(); }).catch(fail("en-msg")); });
      });
    }).catch(fail("pg-msg"));
  };

  // ---------- Obligations & risk ----------
  routes.compliance = function (seg) {
    var tab = seg[0] || "calendar";
    return shell("Obligations & risk", "Every filing and payment from the client's jurisdiction pack, with risk scores, penalty estimates and draft reminders (T-30, T-14, T-7, T-1). Nothing is sent.", true).then(function (b) {
      if (b === null) return;
      $("#pg").innerHTML = tabs([["calendar", "Calendar"], ["quarters", "Q1–Q4"], ["risk", "Risk"], ["reminders", "Reminders"], ["penalties", "Penalty estimator"], ["portfolio", "All clients"]], tab) + '<div id="cp"></div>';
      bindTabs("compliance");
      var cp = $("#cp"), y = new Date().getFullYear();
      if (tab === "portfolio") return api("/api/compliance/overview").then(function (o) {
        cp.innerHTML = table(["Score", "Band", "Client", "Jurisdiction", "Overdue", "Next due", "VAT registration", "Needs data"], o.clients.map(function (c) {
          return "<tr><td>" + (c.risk == null ? "—" : c.risk) + "</td><td>" + (c.band ? band(c.band) : esc(c.status)) + "</td><td>" + esc(c.name) + (c.demo ? ' <span class="demo">EXAMPLE</span>' : "") + "</td><td>" + esc([c.country, c.subdivision, c.legal_form, c.size_tier].filter(Boolean).join(" · ")) + "</td><td>" + (c.overdue || 0) + "</td><td>" +
            esc((c.next || []).map(function (n) { return n.due + " " + n.name; }).join("; ")) + "</td><td>" + esc(c.vat_registration ? c.vat_registration.result + (c.vat_registration.register_by ? " by " + c.vat_registration.register_by : "") : "") + "</td><td>" + esc((c.needs_data || []).join("; ")) + "</td></tr>";
        }));
      }).catch(fail("cp"));
      if (tab === "calendar") return get("/compliance/calendar").then(function (c) {
        cp.innerHTML = table(["Due", "Obligation", "Period end", "Authority", "Status", "Days", "Automated", ""], c.items.map(function (i) {
          return "<tr><td>" + esc(i.due) + "</td><td>" + esc(i.name) + "</td><td>" + esc(i.period_end) + "</td><td>" + esc(i.authority || "") + "</td><td>" + chip(i.status) + "</td><td>" + i.days_left + "</td><td>" + (i.automated ? "yes" : "manual") + "</td><td>" +
            (i.done ? '<span class="chip ok">' + esc(i.done.status) + " " + esc(i.done.done_on) + "</span>" : '<button class="btn" data-mark="' + esc(JSON.stringify({ key: i.key, obligation: i.obligation, period_end: i.period_end, due: i.due })) + '">Mark done…</button>') + "</td></tr>";
        })) + (c.needs_data.length ? "<h3>Needs data</h3><ul>" + c.needs_data.map(function (n) { return "<li>" + esc(n.name) + ": " + esc(n.needs) + "</li>"; }).join("") + "</ul>" : "") +
          (c.event_driven.length ? "<h3>Event-driven</h3><ul>" + c.event_driven.map(function (n) { return "<li>" + esc(n.name) + " — " + esc(n.event || "") + "</li>"; }).join("") + "</ul>" : "") +
          (c.pending.length ? "<h3>PENDING rules (not calculated)</h3><ul>" + c.pending.map(function (n) { return "<li>" + esc(n.name) + "</li>"; }).join("") + "</ul>" : "") + '<p class="muted">' + esc(c.note) + "</p>";
        $$("[data-mark]").forEach(function (btn) { btn.addEventListener("click", function () {
          var d = JSON.parse(btn.getAttribute("data-mark"));
          E.openModal("<h2>Mark " + esc(d.obligation) + " done</h2>" + field("mk-on", "Filed / paid on", inp("mk-on", E.today(), "date")) + field("mk-ap", "Approval reference (if filed through Folionyx)", inp("mk-ap", "")) + field("mk-ev", "Evidence (receipt, submission reference)", inp("mk-ev", "")) + field("mk-st", "Status", sel("mk-st", [["done", "Done"], ["not_required", "Not required"]], "done")) + '<div class="row"><button class="btn primary" id="mk-go">Record</button></div><div id="mk-msg"></div>');
          on("mk-go", "click", function () { post("/compliance/mark", Object.assign(d, { done_on: val("mk-on"), approval_ref: val("mk-ap"), evidence: val("mk-ev"), status: val("mk-st") })).then(function () { F.closeModal(); F.route(); }).catch(fail("mk-msg")); });
        }); });
      }).catch(fail("cp"));
      if (tab === "quarters") return get("/compliance/quarters?year=" + y).then(function (q) {
        cp.innerHTML = ["Q1", "Q2", "Q3", "Q4"].map(function (k) { return '<div class="card"><h2>' + k + " " + y + "</h2>" + table(["Due", "Obligation", "Period end"], q.quarters[k].map(function (i) { return "<tr><td>" + esc(i.due) + "</td><td>" + esc(i.name) + "</td><td>" + esc(i.period_end) + "</td></tr>"; })) + "</div>"; }).join("");
      }).catch(fail("cp"));
      if (tab === "risk") return get("/compliance/risk").then(function (r) {
        cp.innerHTML = '<div class="card"><h2>Overall risk ' + r.overall + " " + band(r.band) + '</h2><p class="muted">' + esc(r.method.join(" ")) + " Past late filings: " + r.late_history + "</p></div>" +
          table(["Score", "Band", "Due", "Obligation", "Days", "Penalty exposure"], r.items.filter(function (i) { return !i.done; }).sort(function (a, b) { return b.risk - a.risk; }).map(function (i) { var pe = i.penalty_estimate; return "<tr><td>" + i.risk + "</td><td>" + band(i.risk_band) + "</td><td>" + esc(i.due) + "</td><td>" + esc(i.name) + (i.overdue ? ' <span class="chip bad">overdue</span>' : "") + "</td><td>" + i.days_left + "</td><td>" + (pe ? esc(pe.currency + " " + pe.amount + " (" + pe.basis + ", " + pe.source + ")") : esc(i.penalty ? i.penalty + " - enter figures in the estimator" : "—")) + "</td></tr>"; }));
      }).catch(fail("cp"));
      if (tab === "reminders") return get("/compliance/outbox").then(function (o) {
        cp.innerHTML = '<div class="card"><p>Reminders are <strong>drafts</strong> addressed to the client and serving directors (from the register of directors). Folionyx never emails them: request approval, send them yourself, then mark them sent.</p><button class="btn primary" id="rm-build">Draft due reminders</button><div id="rm-msg"></div></div>' +
          table(["Remind on", "T-", "Subject", "Recipients", "Status", ""], o.outbox.map(function (r) { return "<tr><td>" + esc(r.remind_on) + "</td><td>" + r.offset_days + "</td><td>" + esc(r.subject) + "</td><td>" + esc(r.recipients.map(function (x) { return x.name + (x.email ? " <" + x.email + ">" : " (no address)"); }).join(", ")) + "</td><td>" + esc(r.status) + (r.approval_ref ? " · " + esc(r.approval_ref) : "") + "</td><td>" +
            (r.status === "draft" ? '<button class="btn" data-rq="' + r.id + '">Request approval</button>' : r.status === "approval_requested" ? '<button class="btn" data-sent="' + r.id + '">Mark sent manually</button>' : "") + "</td></tr>"; }));
        on("rm-build", "click", function () { post("/compliance/reminders/build", {}).then(function (x) { msg("rm-msg", x.drafted.length + " reminder(s) drafted.", true); setTimeout(F.route, 600); }).catch(fail("rm-msg")); });
        $$("[data-rq]").forEach(function (b) { b.addEventListener("click", function () { post("/compliance/reminders/request-approval", { id: Number(b.getAttribute("data-rq")) }).then(function () { F.route(); }).catch(fail("rm-msg")); }); });
        $$("[data-sent]").forEach(function (b) { b.addEventListener("click", function () { post("/compliance/reminders/status", { id: Number(b.getAttribute("data-sent")), status: "sent_manually" }).then(function () { F.route(); }).catch(fail("rm-msg")); }); });
      }).catch(fail("cp"));
      if (tab === "penalties") return get("/compliance/penalty-rules").then(function (r) {
        cp.innerHTML = '<div class="card"><div class="form-grid">' + field("pe-rule", "Rule", sel("pe-rule", r.rules.map(function (x) { return [x.id, x.id + " (" + x.currency + ")"]; }))) +
          field("pe-due", "Due date", inp("pe-due", "", "date")) + field("pe-filed", "Filed / paid date", inp("pe-filed", E.today(), "date")) +
          field("pe-amt", "Tax / amount (optional)", inp("pe-amt", "", "number")) + field("pe-emp", "Employees (PAYE) / slips (CRA)", inp("pe-emp", "", "number")) +
          '</div><label><input type="checkbox" id="pe-last"> also late last year (Companies House) / late 3 times in a row (CT600)</label><div class="row"><button class="btn primary" id="pe-go">Estimate</button></div><div id="pe-out"></div>' +
          table(["Rule", "Description", "Status", "Source"], r.rules.map(function (x) { return "<tr><td>" + esc(x.id) + "</td><td>" + esc(x.description) + "</td><td>" + chip(x.status) + "</td><td>" + esc(x.source) + "</td></tr>"; })) + "</div>";
        on("pe-go", "click", function () {
          var rule = val("pe-rule"), i = { due: val("pe-due"), filed: val("pe-filed"), paid: val("pe-filed") };
          if (val("pe-amt")) { i.unpaid_tax = i.tax_due = i.amount = i.tax = Number(val("pe-amt")); }
          if (val("pe-emp")) { i.employees = i.slips = Number(val("pe-emp")); }
          i.late_last_year = i.late_three_in_a_row = val("pe-last");
          post("/compliance/penalty", { rule: rule, inputs: i }).then(function (x) { $("#pe-out").innerHTML = '<div class="okmsg">Estimate: ' + esc(x.currency) + " " + esc(x.amount == null ? "n/a" : x.amount) + "</div>" + pre(x); }).catch(fail("pe-out"));
        });
      }).catch(fail("cp"));
    }).catch(fail("pg-msg"));
  };

  // ---------- Company secretary ----------
  var REGF = { members: [["name", "Name"], ["address", "Address"], ["share_class", "Share class"], ["shares", "Number of shares"], ["entered", "Date entered (YYYY-MM-DD)"]],
    directors: [["name", "Full name"], ["email", "Email (for reminders, optional)"], ["service_address", "Service address"], ["nationality", "Nationality"], ["occupation", "Occupation"], ["dob_month_year", "Month/year of birth"], ["appointed", "Appointed (YYYY-MM-DD)"]],
    psc: [["name", "Name"], ["kind", "individual / relevant legal entity"], ["natures_of_control", "Natures of control (comma-separated)"], ["notifiable_on", "Date became registrable (YYYY-MM-DD)"]],
    charges: [["charge_code", "Charge code"], ["created_on", "Created (YYYY-MM-DD)"], ["persons_entitled", "Persons entitled"], ["description", "Short description"]] };
  routes.cosec = function (seg) {
    var tab = seg[0] || "registers";
    return shell("Company secretary", "Statutory registers (append and cease only), PSC and identity checks, board minutes with key notes, written resolutions and AGM notices.", true).then(function (b) {
      if (b === null) return;
      $("#pg").innerHTML = tabs([["registers", "Registers"], ["checks", "Checks"], ["minutes", "Board minutes"], ["resolution", "Written resolution"], ["agm", "AGM notice"]], tab) + '<div id="cs"></div>';
      bindTabs("cosec");
      var cs = $("#cs");
      if (tab === "registers") return get("/cosec/registers").then(function (R) {
        cs.innerHTML = Object.keys(REGF).map(function (k) {
          var cols = REGF[k].map(function (c) { return c[0]; });
          return '<div class="card"><h2>' + k + " (" + esc(R[k].section) + ")</h2>" + table(cols.concat(["IDV", "Ceased", ""]), R[k].rows.map(function (r) {
            return "<tr>" + cols.map(function (c) { return "<td>" + esc(Array.isArray(r[c]) ? r[c].join(", ") : r[c] == null ? "" : r[c]) + "</td>"; }).join("") + "<td>" + esc(r.idv_status || "") + "</td><td>" + esc(r.ceased || r.resigned || r.satisfied_on || "") + "</td><td>" +
              (r.current ? '<button class="btn" data-cease="' + k + ":" + r.id + '">Cease…</button>' + ((k === "directors" || k === "psc") && r.idv_status === "not verified" ? ' <button class="btn" data-idv="' + k + ":" + r.id + '">IDV done</button>' : "") : "") + "</td></tr>";
          })) + '<button class="btn" data-add="' + k + '">Add entry…</button></div>';
        }).join("") + '<div id="cs-msg"></div>';
        $$("[data-add]").forEach(function (btn) { btn.addEventListener("click", function () {
          var k = btn.getAttribute("data-add");
          E.openModal("<h2>Add to " + k + "</h2>" + REGF[k].map(function (c) { return field("ra-" + c[0], c[1], inp("ra-" + c[0], "")); }).join("") + field("ra-src", "Source document (e.g. stock transfer form, consent to act)", inp("ra-src", "")) + '<div class="row"><button class="btn primary" id="ra-go">Add</button></div><div id="ra-msg"></div>');
          on("ra-go", "click", function () { var e = {}; REGF[k].forEach(function (c) { if (val("ra-" + c[0])) e[c[0]] = val("ra-" + c[0]); }); if (k === "psc" && e.natures_of_control) e.natures_of_control = e.natures_of_control.split(",").map(function (x) { return x.trim(); });
            post("/cosec/add", { register: k, entry: e, source_document: val("ra-src") }).then(function () { F.closeModal(); F.route(); }).catch(fail("ra-msg")); });
        }); });
        $$("[data-cease]").forEach(function (btn) { btn.addEventListener("click", function () {
          var p = btn.getAttribute("data-cease").split(":");
          E.openModal("<h2>Cease entry</h2>" + field("rc-on", "Date", inp("rc-on", E.today(), "date")) + field("rc-src", "Source document", inp("rc-src", "")) + '<div class="row"><button class="btn primary" id="rc-go">Record</button></div><div id="rc-msg"></div>');
          on("rc-go", "click", function () { post("/cosec/cease", { register: p[0], id: Number(p[1]), on: val("rc-on"), source_document: val("rc-src") }).then(function () { F.closeModal(); F.route(); }).catch(fail("rc-msg")); });
        }); });
        $$("[data-idv]").forEach(function (btn) { btn.addEventListener("click", function () { var p = btn.getAttribute("data-idv").split(":"); post("/cosec/idv", { register: p[0], id: Number(p[1]) }).then(function () { F.route(); }).catch(fail("cs-msg")); }); });
      }).catch(fail("cs"));
      if (tab === "checks") return get("/cosec/checks").then(function (c) {
        cs.innerHTML = '<div class="card"><h2>Findings</h2>' + table(["Level", "Check", "Message"], c.findings.map(function (f) { return "<tr><td>" + band(f.level === "high" ? "high" : f.level === "medium" ? "medium" : "low") + "</td><td>" + esc(f.check) + "</td><td>" + esc(f.message) + "</td></tr>"; })) + "<p class=\"muted\">Total shares: " + c.total_shares + ". Filings that follow (PSC01, PSC07, AP01, CS01) are prepared on Filings and need approval.</p></div>";
      }).catch(fail("cs"));
      if (tab === "minutes") {
        cs.innerHTML = '<div class="card"><div class="form-grid">' + field("bm-date", "Date", inp("bm-date", E.today(), "date")) + field("bm-place", "Place", inp("bm-place", "")) + field("bm-chair", "Chair", inp("bm-chair", "")) + field("bm-present", "Present (comma-separated)", inp("bm-present", "")) + field("bm-int", "Declarations of interest", inp("bm-int", "")) + "</div>" +
          field("bm-items", "Agenda items — one per line: Title | Discussion | Resolution", '<textarea id="bm-items" rows="6"></textarea>') + field("bm-notes", "Key notes — one per line", '<textarea id="bm-notes" rows="4"></textarea>') + field("bm-act", "Actions — one per line: Who | What | By", '<textarea id="bm-act" rows="3"></textarea>') +
          '<div class="row"><button class="btn primary" id="bm-go">Save minutes</button></div><div id="bm-out"></div></div>';
        on("bm-go", "click", function () {
          var lines = function (id) { return val(id).split("\n").map(function (l) { return l.trim(); }).filter(Boolean); };
          post("/cosec/minutes", { minutes: { date: val("bm-date"), place: val("bm-place"), chair: val("bm-chair"), present: val("bm-present").split(",").map(function (x) { return x.trim(); }).filter(Boolean), interests: val("bm-int"),
            items: lines("bm-items").map(function (l) { var p = l.split("|"); return { title: (p[0] || "").trim(), discussion: (p[1] || "").trim(), resolution: (p[2] || "").trim() }; }), key_notes: lines("bm-notes"),
            actions: lines("bm-act").map(function (l) { var p = l.split("|"); return { who: (p[0] || "").trim(), what: (p[1] || "").trim(), by: (p[2] || "").trim() }; }) } }).then(function (x) { $("#bm-out").innerHTML = '<div class="okmsg">Saved ' + esc(x.path) + "</div>" + pre(x.text); }).catch(fail("bm-out"));
        });
      }
      if (tab === "resolution") {
        cs.innerHTML = '<div class="card"><div class="form-grid">' + field("wr-date", "Date", inp("wr-date", E.today(), "date")) + field("wr-kind", "Type", sel("wr-kind", [["ordinary", "Ordinary"], ["special", "Special"]], "ordinary")) + field("wr-mem", "Eligible members (comma-separated)", inp("wr-mem", "")) + "</div>" +
          field("wr-text", "Resolutions — one per line, completing 'THAT …'", '<textarea id="wr-text" rows="5"></textarea>') + '<p class="muted">A written resolution cannot remove a director or an auditor (s288).</p><div class="row"><button class="btn primary" id="wr-go">Save resolution</button></div><div id="wr-out"></div></div>';
        on("wr-go", "click", function () { post("/cosec/resolution", { resolution: { date: val("wr-date"), kind: val("wr-kind"), eligible_members: val("wr-mem").split(",").map(function (x) { return x.trim(); }).filter(Boolean), resolutions: val("wr-text").split("\n").filter(function (l) { return l.trim(); }).map(function (l) { return { text: l.trim() }; }) } }).then(function (x) { $("#wr-out").innerHTML = '<div class="okmsg">Saved ' + esc(x.path) + "</div>" + pre(x.text); }).catch(fail("wr-out")); });
      }
      if (tab === "agm") {
        cs.innerHTML = '<div class="card"><p class="muted">Public companies: within 6 months of the accounting reference date (s336).</p><div class="form-grid">' + field("ag-ye", "Financial year end", inp("ag-ye", "", "date")) + field("ag-date", "Meeting date", inp("ag-date", "", "date")) + field("ag-place", "Place", inp("ag-place", "")) + "</div>" +
          field("ag-bus", "Business — one per line", '<textarea id="ag-bus" rows="5">To receive the annual accounts and reports\nTo re-appoint the auditors and authorise the directors to fix their remuneration</textarea>') + '<div class="row"><button class="btn primary" id="ag-go">Save notice</button></div><div id="ag-out"></div></div>';
        on("ag-go", "click", function () { post("/cosec/agm", { agm: { year_end_date: val("ag-ye"), meeting_date: val("ag-date"), place: val("ag-place"), business: val("ag-bus").split("\n").filter(function (l) { return l.trim(); }) } }).then(function (x) { $("#ag-out").innerHTML = '<div class="okmsg">Saved ' + esc(x.path) + "</div>" + pre(x.text); }).catch(fail("ag-out")); });
      }
    }).catch(fail("pg-msg"));
  };

  // ---------- Refunds ----------
  routes.refunds = function () {
    return shell("Refunds", "VAT repayments, CIS deductions suffered and other overpayments: identified from the ledger, claimed only after approval, tracked to receipt.", true).then(function (b) {
      if (b === null) return;
      return Promise.all([get("/refunds"), get("/refunds/suggest")]).then(function (r) {
        var L = r[0], S = r[1].suggestions;
        $("#pg").innerHTML = '<div class="card"><h2>Open £' + money(L.open_pence) + " · received £" + money(L.received_pence) + "</h2>" +
          table(["Type", "Period", "Amount", "Status", "Basis", "Approval", ""], L.refunds.map(function (x) { return "<tr><td>" + esc(x.kind) + "</td><td>" + esc(x.period || "") + '</td><td class="n">' + money(x.amount) + "</td><td>" + esc(x.status) + "</td><td>" + esc(x.basis) + "</td><td>" + esc(x.approval_ref || "") + "</td><td>" +
            (x.status === "identified" ? '<button class="btn" data-rfa="' + x.id + '">Request approval</button> <button class="btn" data-rfc="' + x.id + '">Mark claimed…</button>' : x.status === "claimed" ? '<button class="btn" data-rfr="' + x.id + '">Mark received…</button>' : "") + "</td></tr>"; })) + "</div>" +
          '<div class="card"><h2>Suggestions from the ledger</h2>' + table(["Type", "Period", "Amount", "Basis", ""], S.map(function (s, i) { return "<tr><td>" + esc(s.kind) + "</td><td>" + esc(s.period) + '</td><td class="n">' + money(s.amount) + "</td><td>" + esc(s.basis) + '</td><td><button class="btn" data-sg="' + i + '">Track</button></td></tr>'; })) + '</div><div id="rf-msg"></div>';
        $$("[data-sg]").forEach(function (btn) { btn.addEventListener("click", function () { var s = S[Number(btn.getAttribute("data-sg"))]; post("/refunds", s).then(function () { F.route(); }).catch(fail("rf-msg")); }); });
        $$("[data-rfa]").forEach(function (btn) { btn.addEventListener("click", function () { post("/refunds/request-approval", { id: Number(btn.getAttribute("data-rfa")) }).then(function (a) { msg("rf-msg", "Approval requested: " + a.approval_ref, true); }).catch(fail("rf-msg")); }); });
        $$("[data-rfc]").forEach(function (btn) { btn.addEventListener("click", function () { var ap = prompt("Approved approval reference (Refund claim or the filing that carries it)"); if (ap) post("/refunds/move", { id: Number(btn.getAttribute("data-rfc")), status: "claimed", approval_ref: ap.trim() }).then(function () { F.route(); }).catch(fail("rf-msg")); }); });
        $$("[data-rfr]").forEach(function (btn) { btn.addEventListener("click", function () { var a = prompt("Amount received in pence (from the bank statement)"); if (a) post("/refunds/move", { id: Number(btn.getAttribute("data-rfr")), status: "received", received_amount: Number(a) }).then(function () { F.route(); }).catch(fail("rf-msg")); }); });
      });
    }).catch(fail("pg-msg"));
  };

  // ---------- VAT registration ----------
  routes.vatreg = function () {
    return shell("VAT registration", "UK rolling 12-month test from the ledger (plus the 30-day forward test), Canada small-supplier test and US state economic nexus.", true).then(function (b) {
      if (b === null) return;
      return get("/vatreg/uk").then(function (u) {
        $("#pg").innerHTML = '<div class="card"><h2>UK: ' + esc(u.result) + "</h2><p>Threshold £" + esc(u.threshold_gbp) + " (" + esc(u.threshold_source) + "). Rolling 12 months now: £" + money(u.current_rolling_12_pence) + ".</p><p class=\"muted\">" + esc(u.basis) + "</p>" +
          (u.register_by ? '<div class="err">Register by ' + esc(u.register_by) + "; effective date " + esc(u.effective_date) + ". " + esc(u.rule) + '</div><button class="btn primary" id="vr-req">Request approval to register</button>' : "") + (u.warning ? '<div class="note">Within 20% of the threshold.</div>' : "") + (u.note ? '<div class="note">' + esc(u.note) + "</div>" : "") +
          table(["Month", "Rolling 12 months £"], u.rolling.map(function (r) { return "<tr><td>" + esc(r.month_end) + '</td><td class="n">' + money(r.rolling_12_pence) + "</td></tr>"; })) +
          field("vr-exp", "Expected taxable turnover in the next 30 days alone (£)", inp("vr-exp", "", "number")) + '<button class="btn" id="vr-fwd">Run forward test</button><div id="vr-msg"></div></div>' +
          '<div class="card"><h2>US state nexus</h2>' + field("vr-us", "Sales by state as JSON, e.g. {\"US-CA\": {\"sales\": 600000}, \"US-NY\": {\"sales\": 600000, \"transactions\": 120}}", '<textarea id="vr-us" rows="3"></textarea>') + '<button class="btn" id="vr-us-go">Check</button><div id="vr-us-out"></div></div>' +
          '<div class="card"><h2>Canada GST/HST</h2>' + field("vr-ca", "Last four calendar quarters of taxable supplies, oldest first (comma-separated, CAD)", inp("vr-ca", "")) + '<button class="btn" id="vr-ca-go">Check</button><div id="vr-ca-out"></div></div>';
        on("vr-req", "click", function () { post("/vatreg/request-approval", {}).then(function (a) { msg("vr-msg", "Approval requested: " + a.approval_ref + ". Registration is made by a person on GOV.UK after approval.", true); }).catch(fail("vr-msg")); });
        on("vr-fwd", "click", function () { get("/vatreg/uk?expected_next_30_days=" + encodeURIComponent(val("vr-exp"))).then(function (x) { $("#vr-msg").innerHTML = pre({ result: x.result, register_by: x.register_by, effective_date: x.effective_date, rule: x.rule }); }).catch(fail("vr-msg")); });
        on("vr-us-go", "click", function () { var d; try { d = JSON.parse(val("vr-us") || "{}"); } catch (e) { return msg("vr-us-out", "Invalid JSON", false); } post("/vatreg/us", { sales_by_state: d }).then(function (x) { $("#vr-us-out").innerHTML = pre(x.states); }).catch(fail("vr-us-out")); });
        on("vr-ca-go", "click", function () { post("/vatreg/ca", { quarters: val("vr-ca").split(",").map(Number) }).then(function (x) { $("#vr-ca-out").innerHTML = pre(x); }).catch(fail("vr-ca-out")); });
      });
    }).catch(fail("pg-msg"));
  };

  // ---------- Tax savings ----------
  routes.taxsavings = function () {
    return shell("Tax savings", "Lawful statutory reliefs only, each with eligibility questions, the evidence needed and its official source. GAAR / DOTAS arrangements are excluded. Outputs are recommendations that need approval.", true).then(function (b) {
      if (b === null) return;
      var facts = {};
      function render(r) {
        if (r.status === "PENDING") { $("#pg").innerHTML = '<div class="card"><h2>' + chip("PENDING") + "</h2><p>" + esc(r.note) + "</p></div>"; return; }
        $("#pg").innerHTML = '<div class="card">' + field("ts-profit", "Taxable profit for the period (£, from the CT computation)", inp("ts-profit", facts.taxable_profit || "", "number")) + field("ts-assoc", "Associated companies", inp("ts-assoc", facts.associated_companies || "", "number")) + "</div>" +
          r.candidates.map(function (c) {
            return '<div class="card"><h2>' + esc(c.name) + " " + band(c.eligibility === "likely" ? "low" : c.eligibility === "needs information" ? "medium" : "high").replace(/>.*</, ">" + esc(c.eligibility) + "<") + '</h2><p class="muted">' + esc(c.reason) + " · source " + esc(c.source) + "</p><div class=\"form-grid\">" +
              c.questions.map(function (q) { var id = "tq-" + q.key; return field(id, esc(q.question), q.type === "bool" ? sel(id, [["", "—"], ["true", "Yes"], ["false", "No"]], q.answer == null ? "" : String(q.answer)) : inp(id, q.answer == null ? "" : q.answer, "number")); }).join("") + "</div>" +
              "<p><strong>Evidence:</strong> " + esc(c.evidence_required.join("; ")) + "</p><p class=\"muted\">" + esc(c.note) + "</p>" +
              (c.illustrative_ct_saving_gbp != null ? '<div class="okmsg">Illustrative CT saving £' + esc(c.illustrative_ct_saving_gbp) + " — " + esc(c.saving_basis) + "</div>" : "") +
              (c.eligibility === "likely" ? '<button class="btn" data-rec="' + esc(c.id) + '">Send for approval as a recommendation</button>' : "") + "</div>";
          }).join("") + '<div class="row"><button class="btn primary" id="ts-run">Re-check with these answers</button></div><div id="ts-msg"></div><div class="card"><h3>Excluded</h3><ul>' + r.excluded.map(function (x) { return "<li>" + esc(x.name) + " (" + esc(x.source) + ")</li>"; }).join("") + '</ul><p class="muted">' + esc(r.disclaimer) + "</p></div>";
        on("ts-run", "click", run);
        $$("[data-rec]").forEach(function (btn) { btn.addEventListener("click", function () { collect(); post("/tax/recommend", { relief: btn.getAttribute("data-rec"), facts: facts }).then(function (a) { msg("ts-msg", "Approval requested: " + a.approval_ref, true); }).catch(fail("ts-msg")); }); });
      }
      function collect() {
        $$("[id^=tq-]").forEach(function (e) { var k = e.id.slice(3), v = e.value; if (v === "") delete facts[k]; else facts[k] = v === "true" ? true : v === "false" ? false : Number(v); });
        if (val("ts-profit") !== "") facts.taxable_profit = Number(val("ts-profit")); if (val("ts-assoc") !== "") facts.associated_companies = Number(val("ts-assoc"));
      }
      function run() { collect(); post("/tax/review", { facts: facts }).then(render).catch(fail("ts-msg")); }
      return post("/tax/review", { facts: {} }).then(render);
    }).catch(fail("pg-msg"));
  };

  // ---------- News ----------
  routes.news = function (seg, params) {
    params = params || {};
    var qs = ["jurisdiction", "topic", "source", "client", "q"].filter(function (k) { return params[k]; }).map(function (k) { return k + "=" + encodeURIComponent(params[k]); }).join("&");
    return Promise.all([api("/api/news" + (qs ? "?" + qs : "")), api("/api/news/sources")]).then(function (r) {
      var N = r[0], S = r[1].sources, f = N.filters;
      function opt(id, list, cur) { return sel(id, [["", "All"]].concat(list.map(function (x) { return [x, x]; })), cur || ""); }
      F.main.innerHTML = '<h1>News</h1><p class="sub">Official and permitted feeds only, tagged by jurisdiction and topic and linked to clients. Paywalled sources stay off until a licence key is set; nothing is scraped.</p>' +
        '<div class="toolbar">' + opt("nw-j", f.jurisdictions, params.jurisdiction) + opt("nw-t", f.topics, params.topic) + opt("nw-s", f.sources, params.source) + opt("nw-c", f.clients, params.client) + inp("nw-q", params.q || "", "search", ' placeholder="Search headlines"') +
        '<button class="btn" id="nw-f">Filter</button><button class="btn primary" id="nw-r">Refresh enabled feeds</button></div><div id="nw-msg"></div>' +
        table(["Published", "Headline", "Source", "Jurisdictions", "Topics", "Clients"], N.items.map(function (i) {
          return "<tr><td>" + esc((i.published || i.fetched_at || "").slice(0, 10)) + "</td><td>" + (i.link && /^https?:\/\//.test(i.link) ? '<a href="' + esc(i.link) + '" target="_blank" rel="noopener noreferrer">' + esc(i.title) + "</a>" : esc(i.title)) + (i.summary ? '<div class="muted">' + esc(i.summary) + "</div>" : "") + "</td><td>" + esc(i.source) + "</td><td>" + esc(i.jurisdictions.join(", ")) + "</td><td>" + esc(i.topics.join(", ")) + "</td><td>" + esc(i.clients.map(function (c) { return c.name + " (" + c.why + ")"; }).join("; ")) + "</td></tr>";
        })) + '<div class="card"><h2>Sources</h2>' + table(["Source", "Kind", "Enabled", "Why", "Terms"], S.map(function (s) { return "<tr><td>" + esc(s.name) + "</td><td>" + esc(s.kind) + "</td><td>" + (s.enabled ? '<span class="chip ok">on</span>' : '<span class="chip">off</span>') + "</td><td>" + esc(s.reason) + "</td><td>" + chip(s.terms_status) + " " + esc(s.terms) + "</td></tr>"; })) + "</div>" +
        '<div class="card"><h2>Watch list</h2><p class="muted">Link items to a client by name, ticker (TICKER:XYZ, Yahoo opt-in) or SEC CIK (CIK:0000320193).</p>' + inp("nw-ws", "", "text", ' placeholder="client folder (slug)"') + inp("nw-wt", "", "text", ' placeholder="term"') + '<button class="btn" id="nw-wa">Add</button></div>';
      on("nw-f", "click", function () { var p = { jurisdiction: val("nw-j"), topic: val("nw-t"), source: val("nw-s"), client: val("nw-c"), q: val("nw-q") }; location.hash = "#/news?" + Object.keys(p).filter(function (k) { return p[k]; }).map(function (k) { return k + "=" + encodeURIComponent(p[k]); }).join("&"); });
      on("nw-r", "click", function () { post("/api/news/refresh", {}).then(function (x) { msg("nw-msg", x.results.filter(function (y) { return y.status !== "skipped"; }).map(function (y) { return y.source + ": " + y.status + " (+" + (y.added || 0) + ")"; }).join(" · ") || "No enabled sources", true); setTimeout(F.route, 900); }).catch(fail("nw-msg")); });
      on("nw-wa", "click", function () { post("/api/news/watch", { slug: val("nw-ws"), term: val("nw-wt") }).then(function () { F.route(); }).catch(fail("nw-msg")); });
    }).catch(function (e) { F.main.innerHTML = '<div class="err">' + esc(e.message) + "</div>"; });
  };

  var top = (location.hash.replace(/^#\/?/, "").split(/[/?]/)[0]) || "";
  if (["profile", "compliance", "cosec", "refunds", "vatreg", "taxsavings", "news"].indexOf(top) >= 0) F.route();
})();
