/* Folionyx UI — vanilla JS, no build step, no external requests. */
(function () {
  "use strict";
  var $main = document.getElementById("main");
  var $modal = document.getElementById("modal");
  var cache = {};

  // ---------- utils ----------
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }
  function api(path, opts) {
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) { var e = new Error(j.error || ("HTTP " + r.status)); e.status = r.status; throw e; } return j; });
    });
  }
  function cached(key, fn) { if (!cache[key]) cache[key] = fn(); return cache[key]; }
  function file(path) { return cached("f:" + path, function () { return api("/api/file?path=" + encodeURIComponent(path)).then(function (j) { return j.content; }); }); }
  function parseCSV(text) {
    var rows = [], row = [], f = "", q = false, i, c;
    for (i = 0; i < text.length; i++) {
      c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
      else if (c === '"') q = true;
      else if (c === ",") { row.push(f); f = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(f); f = ""; if (row.length > 1 || row[0] !== "") rows.push(row); row = []; }
      else f += c;
    }
    if (f !== "" || row.length) { row.push(f); rows.push(row); }
    var head = rows.shift() || [];
    return { head: head, rows: rows.map(function (r) { var o = {}; head.forEach(function (h, k) { o[h] = r[k] == null ? "" : r[k]; }); return o; }) };
  }
  function dirname(p) { var i = p.lastIndexOf("/"); return i < 0 ? "" : p.slice(0, i); }
  function joinPath(base, rel) {
    var parts = (base ? base.split("/") : []).concat(rel.split("/")), out = [];
    parts.forEach(function (x) { if (!x || x === ".") return; if (x === "..") out.pop(); else out.push(x); });
    return out.join("/");
  }
  function fmtDate(d) { return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }); }
  function iso(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }
  function initials(n) { return n.replace(/Bot$/, "").replace(/[a-z]/g, "").slice(0, 2) || n.slice(0, 2); }

  // ---------- markdown ----------
  function inline(s, base) {
    s = esc(s);
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>");
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, function (m, t, href) {
      var h = href.replace(/&amp;/g, "&");
      if (/^https?:/i.test(h)) return '<a href="' + esc(h) + '" target="_blank" rel="noopener noreferrer">' + t + "</a>";
      var target = joinPath(base, h.split("#")[0]);
      return '<a href="#/files?path=' + encodeURIComponent(target) + '">' + t + "</a>";
    });
    s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
    return s;
  }
  function splitRow(line) { return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(function (c) { return c.trim(); }); }
  function md(text, path) {
    var base = dirname(path || ""), lines = text.replace(/\r/g, "").split("\n"), out = [], i = 0, para = [];
    function flush() { if (para.length) { out.push("<p>" + inline(para.join(" "), base) + "</p>"); para = []; } }
    while (i < lines.length) {
      var l = lines[i];
      if (/^```/.test(l)) { flush(); var code = []; i++; while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]); i++; out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>"); continue; }
      var h = l.match(/^(#{1,6})\s+(.*)$/);
      if (h) { flush(); out.push("<h" + h[1].length + ">" + inline(h[2], base) + "</h" + h[1].length + ">"); i++; continue; }
      if (/^\s*(---|\*\*\*)\s*$/.test(l)) { flush(); out.push("<hr>"); i++; continue; }
      if (/^\s*\|/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
        flush(); var hd = splitRow(l); i += 2; var body = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) body.push(splitRow(lines[i++]));
        out.push("<table><thead><tr>" + hd.map(function (c) { return "<th>" + inline(c, base) + "</th>"; }).join("") + "</tr></thead><tbody>" +
          body.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + inline(c, base) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table>");
        continue;
      }
      if (/^>\s?/.test(l)) { flush(); var bq = []; while (i < lines.length && /^>\s?/.test(lines[i])) bq.push(lines[i++].replace(/^>\s?/, "")); out.push("<blockquote>" + md(bq.join("\n"), path) + "</blockquote>"); continue; }
      if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
        flush(); var ordered = /^\s*\d+\./.test(l), items = [];
        while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
          var it = lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, "");
          while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) it += " " + lines[i++].trim();
          it = inline(it, base).replace(/^\[ \]\s*/, "☐ ").replace(/^\[x\]\s*/i, "☑ ");
          items.push("<li>" + it + "</li>");
        }
        out.push((ordered ? "<ol>" : "<ul>") + items.join("") + (ordered ? "</ol>" : "</ul>")); continue;
      }
      if (/^\s*$/.test(l)) { flush(); i++; continue; }
      para.push(l.replace(/\s{2,}$/, "")); i++;
    }
    flush();
    return out.join("\n");
  }

  // ---------- router ----------
  var routes = {};
  function route() {
    var h = location.hash.replace(/^#\/?/, "") || "dashboard";
    var qi = h.indexOf("?"), name = qi < 0 ? h : h.slice(0, qi), params = {};
    if (qi >= 0) h.slice(qi + 1).split("&").forEach(function (kv) { var p = kv.split("="); params[decodeURIComponent(p[0])] = decodeURIComponent(p[1] || ""); });
    var seg = name.split("/"), top = seg[0];
    document.querySelectorAll("#nav a").forEach(function (a) { a.classList.toggle("active", a.getAttribute("data-route") === top); });
    var fn = routes[top] || routes.dashboard;
    $main.innerHTML = '<div class="loading">Loading…</div>';
    Promise.resolve(fn(seg.slice(1), params)).catch(function (e) { $main.innerHTML = '<div class="card"><h2>Something went wrong</h2><p class="err">' + esc(e.message) + "</p></div>"; });
    window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", route);

  // ---------- data ----------
  var COA = [
    { id: "frs102", label: "FRS 102", path: "chart-of-accounts/frs-102-small-medium.csv" },
    { id: "frs105", label: "FRS 105 micro", path: "chart-of-accounts/frs-105-micro-entity.csv" },
    { id: "ifrs", label: "IFRS", path: "chart-of-accounts/ifrs.csv" },
    { id: "sole", label: "Sole trader / partnership", path: "chart-of-accounts/sole-trader-partnership.csv" }
  ];
  function squad() { return cached("squad", function () { return api("/api/squad"); }); }
  function deadlines() {
    return cached("dl", function () {
      return Promise.all([file("deadlines/compliance-calendar-2026-27.csv"), file("deadlines/recurring-and-relative-rules.csv")]).then(function (r) {
        return { dated: parseCSV(r[0]).rows, rules: parseCSV(r[1]).rows };
      });
    });
  }
  function eventsBetween(dl, from, to) {
    var ev = [];
    dl.dated.forEach(function (r) { var d = new Date(r.date + "T12:00:00"); if (d >= from && d <= to) ev.push({ date: d, title: r.obligation, cat: r.category, owner: r.owner, notes: r.notes, src: r.source }); });
    dl.rules.forEach(function (r) {
      if (r.frequency !== "monthly" || !r.day_of_month) return;
      var d = new Date(from.getFullYear(), from.getMonth(), 1, 12);
      while (d <= to) { var x = new Date(d.getFullYear(), d.getMonth(), +r.day_of_month, 12); if (x >= from && x <= to) ev.push({ date: x, title: r.obligation, cat: r.category, owner: r.owner, notes: r.rule, recurring: true, src: r.source }); d.setMonth(d.getMonth() + 1); }
    });
    return ev.sort(function (a, b) { return a.date - b.date; });
  }
  function catClass(c) { return "c-" + String(c || "").replace(/[^A-Za-z]/g, ""); }

  // ---------- dashboard ----------
  routes.dashboard = function () {
    return Promise.all([squad(), api("/api/clients"), api("/api/checklists"), deadlines(), Promise.all(COA.map(function (c) { return file(c.path); }))]).then(function (r) {
      var sq = r[0], clients = r[1].clients, cls = r[2], dl = r[3];
      var counts = r[4].map(function (t) { return parseCSV(t).rows.length; });
      var now = new Date(), soon = new Date(now.getTime() + 120 * 864e5);
      var up = eventsBetween(dl, new Date(now.getFullYear(), now.getMonth(), now.getDate()), soon);
      var next = up.filter(function (e) { return !e.recurring; })[0];
      var html = '<h1>Dashboard</h1><p class="sub">Folionyx — the LedgerLead squad\'s UK practice suite. Templates, checklists, archive and deadlines in one place.</p>';
      html += '<div class="grid g4">' +
        stat("Clients", clients.length, clients.length ? "in archive/" : "none yet — add one") +
        stat("Squad agents", sq.agents.length, "led by " + esc(sq.lead)) +
        stat("Checklists", cls.length, "interactive, saved in this browser") +
        stat("Accounts", counts.reduce(function (a, b) { return a + b; }, 0), COA.map(function (c, i) { return c.label + " " + counts[i]; }).join(" · ")) +
        stat("Next statutory date", next ? fmtDate(next.date) : "—", next ? esc(next.title) : "") + "</div>";
      html += '<div class="section-title">Coming up (next 120 days)</div><div class="card">' +
        (up.slice(0, 8).map(function (e) { return '<div class="list-ev"><div class="d">' + fmtDate(e.date) + '</div><div><span class="ev ' + catClass(e.cat) + '" style="display:inline-block">' + esc(e.cat) + "</span> " + esc(e.title) + ' <span class="muted">· ' + esc(e.owner) + (e.recurring ? " · monthly" : "") + "</span></div></div>"; }).join("") || '<p class="muted">Nothing in the window.</p>') +
        '<p style="margin:10px 0 0"><a href="#/deadlines">Open the calendar →</a></p></div>';
      html += '<div class="section-title">The squad</div><div class="grid g3">' + sq.agents.map(agentCard).join("") + "</div>";
      html += '<div class="section-title">Quick links</div><div class="card chips">' +
        [["GAP-ANALYSIS.md", "Gap analysis"], ["README.md", "Pack README"], ["SOURCES.md", "Sources"], ["archive/RETENTION-POLICY.md", "Retention policy"], ["policies/DATA-PROTECTION-AND-ACCESS.md", "Data protection"], ["squad/ROLES-AND-RACI.md", "RACI"], ["templates/engagement-letter.md", "Engagement letter"], ["templates/aml-kyc-cdd.md", "AML / CDD"], ["templates/approval-log.csv", "Approval log"]]
          .map(function (l) { return '<a class="btn" href="#/files?path=' + encodeURIComponent(l[0]) + '">' + l[1] + "</a>"; }).join("") + "</div>";
      $main.innerHTML = html;
    });
  };
  function stat(k, v, s) { return '<div class="card stat"><div class="k">' + k + '</div><div class="v">' + esc(v) + '</div><div class="s">' + s + "</div></div>"; }
  function agentCard(a) {
    return '<div class="card agent"><h3><span class="avatar">' + esc(initials(a.name)) + "</span>" + esc(a.name) + (a.isNew ? ' <span class="badge">NEW</span>' : "") + '</h3><div class="role">' + esc(a.role) + "</div><p>" + esc(a.summary) + '</p><div class="chips">' +
      a.owns.map(function (o) { return '<span class="chip">' + esc(o) + "</span>"; }).join("") + "</div>" +
      (a.checklists.length ? '<p style="margin:10px 0 0;font-size:12.5px">Checklists: ' + a.checklists.map(function (c) { return '<a href="#/checklists/' + c + '">' + c + "</a>"; }).join(", ") + "</p>" : "") + "</div>";
  }

  // ---------- squad ----------
  routes.squad = function () {
    return Promise.all([squad(), file("squad/ROLES-AND-RACI.md")]).then(function (r) {
      $main.innerHTML = '<h1>Squad &amp; RACI</h1><p class="sub">' + esc(r[0].approvalGate) + '</p><div class="grid g3">' + r[0].agents.map(agentCard).join("") + '</div><div class="section-title">Roles and RACI</div><div class="card md">' + md(r[1], "squad/ROLES-AND-RACI.md") + "</div>";
    });
  };

  // ---------- files ----------
  var openDirs = { "": true, archive: true };
  routes.files = function (seg, params) {
    var sel = params.path || "README.md";
    dirname(sel).split("/").reduce(function (acc, p) { var x = acc ? acc + "/" + p : p; openDirs[x] = true; return x; }, "");
    return cached("tree", function () { return api("/api/tree"); }).then(function (tree) {
      $main.innerHTML = '<h1>Files</h1><p class="sub">Browse the whole pack. Markdown is rendered; CSV files open as tables.</p><div class="files"><div class="card tree" id="tree"></div><div class="card doc" id="doc"><div class="loading">Loading…</div></div></div>';
      renderTree(tree, sel);
      showFile(sel);
    });
  };
  function renderTree(tree, sel) {
    function walk(n) {
      if (n.type === "file") return '<li><div class="node' + (n.path === sel ? " sel" : "") + '" data-file="' + esc(n.path) + '"><span class="caret"></span>' + (n.ext === ".csv" ? "▦" : "📄") + " " + esc(n.name) + "</div></li>";
      var open = !!openDirs[n.path];
      return '<li><div class="node" data-dir="' + esc(n.path) + '"><span class="caret">' + (open ? "▾" : "▸") + "</span>📁 " + esc(n.name) + "</div>" + (open ? "<ul>" + n.children.map(walk).join("") + "</ul>" : "") + "</li>";
    }
    var el = document.getElementById("tree");
    el.innerHTML = "<ul>" + tree.children.map(walk).join("") + "</ul>";
    el.onclick = function (e) {
      var n = e.target.closest(".node"); if (!n) return;
      if (n.dataset.dir != null) { openDirs[n.dataset.dir] = !openDirs[n.dataset.dir]; renderTree(tree, sel); }
      else location.hash = "#/files?path=" + encodeURIComponent(n.dataset.file);
    };
  }
  function showFile(path) {
    var doc = document.getElementById("doc");
    var dirMatch = !/\.[a-z]+$/i.test(path);
    if (dirMatch) path = path.replace(/\/$/, "") + "/README.md";
    file(path).then(function (txt) {
      var crumb = '<div class="crumb">ledgerlead / ' + esc(path).split("/").join(" / ") + "</div>";
      if (/\.csv$/i.test(path)) { var c = parseCSV(txt); doc.innerHTML = crumb + csvTable(c.head, c.rows); }
      else if (/\.md$/i.test(path)) doc.innerHTML = crumb + '<div class="md">' + md(txt, path) + "</div>";
      else doc.innerHTML = crumb + "<pre class=\"mono\">" + esc(txt) + "</pre>";
    }).catch(function (e) { doc.innerHTML = '<p class="err">' + esc(e.message) + ": " + esc(path) + "</p>"; });
  }
  function csvTable(head, rows) {
    return '<div style="overflow:auto"><table class="t"><thead><tr>' + head.map(function (h) { return "<th>" + esc(h) + "</th>"; }).join("") + "</tr></thead><tbody>" +
      rows.map(function (r) { return "<tr>" + head.map(function (h) { return "<td>" + esc(r[h]) + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>" +
      '<p class="muted" style="margin-top:8px">' + rows.length + " row(s). Rows starting EXAMPLE are illustrations only.</p>";
  }

  // ---------- chart of accounts ----------
  routes.coa = function (seg) {
    var cur = COA.filter(function (c) { return c.id === seg[0]; })[0] || COA[0];
    return file(cur.path).then(function (txt) {
      var data = parseCSV(txt), types = {};
      data.rows.forEach(function (r) { types[r.type] = 1; });
      $main.innerHTML = '<h1>Chart of accounts</h1><p class="sub">UK numbering scheme. Switch framework, search by code, name, statement line or note.</p>' +
        '<div class="toolbar"><div class="tabs">' + COA.map(function (c) { return '<button data-id="' + c.id + '" class="' + (c.id === cur.id ? "on" : "") + '">' + c.label + "</button>"; }).join("") + "</div></div>" +
        '<div class="toolbar"><input type="search" id="q" placeholder="Search accounts…" autofocus><select id="ty"><option value="">All types</option>' + Object.keys(types).sort().map(function (t) { return "<option>" + esc(t) + "</option>"; }).join("") + '</select><span class="muted" id="cnt"></span><a class="btn" href="#/files?path=' + encodeURIComponent(cur.path) + '" style="margin-left:auto">Open raw CSV</a></div><div id="tbl"></div>';
      document.querySelector(".tabs").onclick = function (e) { var b = e.target.closest("button"); if (b) location.hash = "#/coa/" + b.dataset.id; };
      function draw() {
        var q = document.getElementById("q").value.toLowerCase(), ty = document.getElementById("ty").value;
        var rows = data.rows.filter(function (r) { return (!ty || r.type === ty) && (!q || (r.code + " " + r.name + " " + r.statement_line + " " + r.notes + " " + r.vat_default).toLowerCase().indexOf(q) >= 0); });
        document.getElementById("cnt").textContent = rows.length + " of " + data.rows.length + " accounts";
        document.getElementById("tbl").innerHTML = '<table class="t"><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Statement line</th><th>VAT default</th><th>Notes</th></tr></thead><tbody>' +
          rows.map(function (r) { return '<tr><td class="mono">' + esc(r.code) + "</td><td><strong>" + esc(r.name) + '</strong></td><td><span class="chip">' + esc(r.type) + "</span></td><td>" + esc(r.statement_line) + "</td><td>" + esc(r.vat_default) + '</td><td class="muted" style="font-size:12px;max-width:420px">' + esc(r.notes) + "</td></tr>"; }).join("") + "</tbody></table>";
      }
      document.getElementById("q").oninput = draw; document.getElementById("ty").onchange = draw; draw();
    });
  };

  // ---------- checklists ----------
  function parseChecklist(text) {
    var lines = text.replace(/\r/g, "").split("\n"), title = "", intro = [], secs = [], cur = null, i = 0, seenTable = false;
    for (; i < lines.length; i++) {
      var l = lines[i], h1 = l.match(/^#\s+(.*)/), h2 = l.match(/^#{2,3}\s+(.*)/);
      if (h1 && !title) { title = h1[1]; continue; }
      if (h2) { cur = { title: h2[1], items: [] }; secs.push(cur); if (!seenTable) intro.push(l); continue; }
      if (/^\s*\|/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
        var hd = splitRow(l).map(function (s) { return s.toLowerCase(); });
        var ti = hd.indexOf("task"), si = hd.indexOf("step"), oi = hd.indexOf("owner");
        i += 2; var body = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) body.push(splitRow(lines[i++]));
        i--;
        if (ti >= 0) {
          seenTable = true;
          if (!cur) { cur = { title: "Steps", items: [] }; secs.push(cur); }
          body.forEach(function (r, k) { cur.items.push({ step: si >= 0 ? r[si] : String(cur.items.length + 1), task: r[ti] || "", owner: oi >= 0 ? r[oi] : "" }); });
        } else if (!seenTable) intro.push(lines.slice(i - body.length - 1, i + 1).join("\n"));
        continue;
      }
      if (!seenTable && !secs.some(function (s) { return s.items.length; })) intro.push(l);
    }
    while (intro.length && (/^\s*$/.test(intro[intro.length - 1]) || /^#{2,3}\s/.test(intro[intro.length - 1]))) intro.pop();
    return { title: title, intro: intro.join("\n"), sections: secs.filter(function (s) { return s.items.length; }) };
  }
  routes.checklists = function (seg) {
    return api("/api/checklists").then(function (list) {
      if (!seg[0]) {
        $main.innerHTML = '<h1>Checklists</h1><p class="sub">Tick steps as you go. Progress is saved in this browser (localStorage) per checklist, client and period — nothing is sent anywhere.</p><div class="grid g3">' +
          list.map(function (c) { var p = progressFor(c.id); return '<a class="card" style="text-decoration:none;color:inherit" href="#/checklists/' + c.id + '"><h3 style="margin:0 0 6px;font-size:15px">' + esc(c.title) + '</h3><div class="muted mono" style="font-size:12px">' + esc(c.path) + '</div><div style="display:flex;align-items:center;gap:8px;margin-top:10px"><div class="progress"><div style="width:' + p + '%"></div></div><span class="muted" style="font-size:12px">' + (p ? p + "% (latest)" : "not started") + "</span></div></a>"; }).join("") + "</div>";
        return;
      }
      var meta = list.filter(function (c) { return c.id === seg[0]; })[0];
      if (!meta) throw new Error("Unknown checklist " + seg[0]);
      return Promise.all([file(meta.path), api("/api/clients")]).then(function (r) { renderChecklist(meta, parseChecklist(r[0]), r[1].clients); });
    });
  };
  function ctxKey(id) { return "folionyx:ctx:" + id; }
  function stateKey(id, ctx) { return "folionyx:chk:" + id + ":" + (ctx.client || "_") + ":" + (ctx.period || "_"); }
  function loadJSON(k, d) { try { return JSON.parse(localStorage.getItem(k)) || d; } catch (e) { return d; } }
  function progressFor(id) {
    var ctx = loadJSON(ctxKey(id), {}), st = loadJSON(stateKey(id, ctx), null);
    if (!st || !st._total) return 0;
    var done = Object.keys(st).filter(function (k) { return k[0] !== "_" && st[k]; }).length;
    return Math.round(100 * done / st._total);
  }
  function renderChecklist(meta, cl, clients) {
    var ctx = loadJSON(ctxKey(meta.id), { client: "", period: "" });
    var owners = {};
    cl.sections.forEach(function (s) { s.items.forEach(function (it) { it.owner.split(/,\s*/).forEach(function (o) { if (o) owners[o.trim()] = 1; }); }); });
    var total = cl.sections.reduce(function (a, s) { return a + s.items.length; }, 0);
    $main.innerHTML = '<p style="margin:0 0 6px"><a href="#/checklists">← All checklists</a></p><h1>' + esc(cl.title) + '</h1><p class="sub mono" style="font-size:12px">' + esc(meta.path) + ' · <a href="#/files?path=' + encodeURIComponent(meta.path) + '">view as document</a></p>' +
      '<div class="card toolbar"><label>Client <select id="cc"><option value="">— Practice / unassigned —</option>' + clients.map(function (c) { return '<option value="' + esc(c.slug) + '"' + (c.slug === ctx.client ? " selected" : "") + ">" + esc(c.name) + "</option>"; }).join("") + '</select></label>' +
      '<label>Period <input type="text" id="pp" placeholder="e.g. 2026-11 or 2025-26" value="' + esc(ctx.period) + '" style="width:170px"></label>' +
      '<label>Owner <select id="ow"><option value="">Everyone</option>' + Object.keys(owners).sort().map(function (o) { return "<option>" + esc(o) + "</option>"; }).join("") + "</select></label>" +
      '<div style="display:flex;align-items:center;gap:10px;flex:1;min-width:220px"><div class="progress"><div id="bar"></div></div><span id="pct" class="muted"></span></div><button class="btn danger" id="reset">Reset ticks</button></div>' +
      (cl.intro.trim() ? '<details class="card" style="margin-top:12px"><summary style="cursor:pointer;font-weight:600">Rules, rates and header fields</summary><div class="md" style="margin-top:10px">' + md(cl.intro, meta.path) + "</div></details>" : "") +
      '<div id="secs"></div>';
    function state() { return loadJSON(stateKey(meta.id, ctx), {}); }
    function save(st) { st._total = total; localStorage.setItem(stateKey(meta.id, ctx), JSON.stringify(st)); localStorage.setItem(ctxKey(meta.id), JSON.stringify(ctx)); }
    function draw() {
      var st = state(), ow = document.getElementById("ow").value, done = 0;
      document.getElementById("secs").innerHTML = cl.sections.map(function (s, si) {
        var rows = s.items.map(function (it, ii) {
          var id = si + ":" + it.step, on = !!st[id]; if (on) done++;
          if (ow && it.owner.indexOf(ow) < 0) return "";
          var gate = /approval gate|client or frank/i.test(it.task + " " + it.owner);
          return '<label class="chk-row' + (on ? " done" : "") + (gate ? " gate-row" : "") + '"><input type="checkbox" data-id="' + esc(id) + '"' + (on ? " checked" : "") + '><span class="step mono">' + esc(it.step) + '</span><span class="task">' + inline(it.task, dirname(meta.path)) + '</span><span class="owner">' + esc(it.owner) + "</span></label>";
        }).join("");
        return rows ? '<div class="chk-sec"><h3>' + esc(s.title) + '</h3><div class="chk-list">' + rows + "</div></div>" : "";
      }).join("") || '<div class="card empty">No steps for this owner.</div>';
      var pct = total ? Math.round(100 * done / total) : 0;
      document.getElementById("bar").style.width = pct + "%";
      document.getElementById("pct").textContent = done + " / " + total + " (" + pct + "%)";
    }
    document.getElementById("secs").onchange = function (e) { var cb = e.target; if (!cb.dataset.id) return; var st = state(); st[cb.dataset.id] = cb.checked; save(st); draw(); };
    document.getElementById("ow").onchange = draw;
    document.getElementById("cc").onchange = function (e) { ctx.client = e.target.value; save(state()); draw(); };
    document.getElementById("pp").onchange = function (e) { ctx.period = e.target.value.trim(); save(state()); draw(); };
    document.getElementById("reset").onclick = function () { if (confirm("Clear all ticks for this checklist, client and period?")) { localStorage.removeItem(stateKey(meta.id, ctx)); draw(); } };
    draw();
  }

  // ---------- deadlines ----------
  var calMonth = null;
  routes.deadlines = function () {
    return deadlines().then(function (dl) {
      var now = new Date(); if (!calMonth) calMonth = new Date(now.getFullYear(), now.getMonth(), 1);
      var cats = {}; dl.dated.concat(dl.rules).forEach(function (r) { cats[r.category] = 1; });
      $main.innerHTML = '<h1>Deadlines</h1><p class="sub">Statutory dates (Nov 2026 – Apr 2028) plus monthly payroll and CIS dates. Client-specific VAT, CT and accounts dates follow the rules table below. Re-check GOV.UK before relying on a date.</p>' +
        '<div class="toolbar"><button class="btn" id="prev">←</button><strong id="mlabel" style="min-width:150px;text-align:center"></strong><button class="btn" id="next">→</button><button class="btn" id="today">Today</button><select id="cat" style="margin-left:auto"><option value="">All categories</option>' + Object.keys(cats).sort().map(function (c) { return "<option>" + esc(c) + "</option>"; }).join("") + '</select><label><input type="checkbox" id="rec" checked> monthly items</label></div>' +
        '<div class="card"><div class="cal" id="cal"></div></div><div class="section-title">Agenda</div><div class="card" id="agenda"></div>' +
        '<div class="section-title">Client-relative and recurring rules</div><div class="card" style="overflow:auto"><table class="t"><thead><tr><th>Obligation</th><th>Category</th><th>Frequency</th><th>Rule</th><th>Owner</th><th>Source</th></tr></thead><tbody>' +
        dl.rules.map(function (r) { return "<tr><td><strong>" + esc(r.obligation) + '</strong></td><td><span class="ev ' + catClass(r.category) + '" style="display:inline-block">' + esc(r.category) + "</span></td><td>" + esc(r.frequency) + "</td><td>" + esc(r.rule) + "</td><td>" + esc(r.owner) + '</td><td class="muted">' + esc(r.source) + "</td></tr>"; }).join("") + "</tbody></table></div>";
      function draw() {
        var cat = document.getElementById("cat").value, rec = document.getElementById("rec").checked;
        var first = new Date(calMonth), start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));
        var end = new Date(start); end.setDate(start.getDate() + 41);
        var ev = eventsBetween(dl, start, new Date(end.getTime() + 864e5)).filter(function (e) { return (!cat || e.cat === cat) && (rec || !e.recurring); });
        document.getElementById("mlabel").textContent = first.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
        var cells = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(function (d) { return '<div class="dow">' + d + "</div>"; });
        for (var d = new Date(start), k = 0; k < 42; k++, d.setDate(d.getDate() + 1)) {
          var key = iso(d), todays = ev.filter(function (e) { return iso(e.date) === key; });
          cells.push('<div class="day' + (d.getMonth() !== first.getMonth() ? " other" : "") + (key === iso(now) ? " today" : "") + '"><div class="num">' + d.getDate() + "</div>" +
            todays.map(function (e) { return '<span class="ev ' + catClass(e.cat) + '" title="' + esc(e.title + " — " + e.owner + (e.notes ? " — " + e.notes : "")) + '">' + esc(e.title) + "</span>"; }).join("") + "</div>");
        }
        document.getElementById("cal").innerHTML = cells.join("");
        var inMonth = ev.filter(function (e) { return e.date.getMonth() === first.getMonth(); });
        document.getElementById("agenda").innerHTML = inMonth.map(function (e) { return '<div class="list-ev"><div class="d">' + fmtDate(e.date) + '</div><div><span class="ev ' + catClass(e.cat) + '" style="display:inline-block">' + esc(e.cat) + "</span> <strong>" + esc(e.title) + '</strong><div class="muted" style="font-size:12.5px">' + esc(e.owner) + (e.notes ? " · " + esc(e.notes) : "") + (e.src ? " · " + esc(e.src) : "") + "</div></div></div>"; }).join("") || '<p class="muted">No items this month.</p>';
      }
      document.getElementById("prev").onclick = function () { calMonth.setMonth(calMonth.getMonth() - 1); draw(); };
      document.getElementById("next").onclick = function () { calMonth.setMonth(calMonth.getMonth() + 1); draw(); };
      document.getElementById("today").onclick = function () { calMonth = new Date(now.getFullYear(), now.getMonth(), 1); draw(); };
      document.getElementById("cat").onchange = draw; document.getElementById("rec").onchange = draw;
      draw();
    });
  };

  // ---------- clients ----------
  routes.clients = function (seg, params) {
    return api("/api/clients").then(function (r) {
      var cl = r.clients, html = '<h1>Clients</h1><p class="sub">Each client is a folder in <span class="mono">archive/</span>, created from the company or individual template.</p>';
      if (params.created) html += '<div class="okmsg">Created <strong>archive/' + esc(params.created) + '</strong> from the template. <a href="#/files?path=' + encodeURIComponent("archive/" + params.created + "/README.md") + '">Open it</a> and start with <span class="mono">00-intake</span> and the <a href="#/checklists/client-onboarding">onboarding checklist</a>.</div>';
      html += '<div class="toolbar"><button class="btn primary" id="new">＋ New client from template</button></div>';
      if (!cl.length) html += '<div class="card empty"><div class="big">◎</div><h2 style="margin:6px 0">No clients yet</h2><p class="muted">When you take on your first business or individual, create their archive folder here. Nothing is filed or sent — this only copies the empty template.</p><button class="btn primary" id="new2">＋ New client from template</button></div>';
      else html += '<table class="t"><thead><tr><th>Client</th><th>Template</th><th>Folder</th><th>Created</th><th></th></tr></thead><tbody>' + cl.map(function (c) {
        return "<tr><td><strong>" + esc(c.name) + '</strong></td><td><span class="chip">' + esc(c.template) + '</span></td><td class="mono">' + esc(c.path) + "</td><td>" + esc(c.created ? c.created.replace("T", " ") : "—") + '</td><td><a class="btn" href="#/files?path=' + encodeURIComponent(c.path + "/README.md") + '">Browse</a> <a class="btn" href="#/checklists/month-end-close">Checklists</a></td></tr>';
      }).join("") + "</tbody></table>";
      $main.innerHTML = html;
      ["new", "new2"].forEach(function (id) { var b = document.getElementById(id); if (b) b.onclick = newClientDialog; });
    });
  };
  function slugify(s) { return s.trim().toLowerCase().replace(/[&+]/g, " and ").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60); }
  function newClientDialog() {
    $modal.innerHTML = '<div class="box" style="width:min(860px,94vw);max-height:88vh;overflow:auto"><h2>New client from template</h2><p class="muted" style="margin:0">Copies an empty template folder into the archive. No data is invented and nothing is sent anywhere.</p>' +
      '<div class="field"><label for="nm">Client legal name</label><input type="text" id="nm" placeholder="As on Companies House or HMRC records" maxlength="120"></div>' +
      '<div class="field"><label for="tp">Template</label><select id="tp"><option value="company">Company / business — archive/_client-template (00–15, 99)</option><option value="individual">Individual / sole trader / landlord — archive/_individual-template (Self Assessment)</option></select></div>' +
      '<details id="ent-wrap"><summary><strong>Jurisdiction</strong> — country, legal form, size tier, group (sets the obligations calendar; the template follows the legal form)</summary><div id="ent"></div></details>' +
      '<div class="note" id="preview">Folder: <span class="mono">archive/…</span></div><div class="err" id="er"></div>' +
      '<div class="row"><button class="btn" id="cx">Cancel</button><button class="btn primary" id="go">Create folder…</button></div></div>';
    $modal.classList.remove("hidden");
    var nm = document.getElementById("nm"), tp = document.getElementById("tp");
    function pv() { document.getElementById("preview").innerHTML = 'Folder: <span class="mono">archive/' + esc(slugify(nm.value) || "…") + "/</span> copied from <span class=\"mono\">archive/" + (tp.value === "company" ? "_client-template" : "_individual-template") + "/</span>"; }
    nm.oninput = pv; tp.onchange = pv; nm.focus();
    if (window.FolionyxGlobal) window.FolionyxGlobal.entityForm(document.getElementById("ent"), {});
    document.getElementById("cx").onclick = closeModal;
    document.getElementById("go").onclick = function () {
      var name = nm.value.trim(), slug = slugify(name), er = document.getElementById("er");
      if (name.length < 2 || !slug) { er.textContent = "Enter the client's legal name."; return; }
      var ent = window.FolionyxGlobal ? window.FolionyxGlobal.readEntity() : null;
      if (!confirm("Create archive/" + slug + "/ from the " + (ent ? "template for the chosen legal form" : tp.value + " template") + "?\n\nThis copies empty template folders only. It will not overwrite anything.")) return;
      api("/api/clients", { method: "POST", headers: { "Content-Type": "application/json", "X-Folionyx": "1" }, body: JSON.stringify({ name: name, template: tp.value, entity: ent, confirm: true }) })
        .then(function (res) { closeModal(); delete cache.tree; location.hash = "#/clients?created=" + encodeURIComponent(res.slug); })
        .catch(function (e) { er.textContent = e.message; });
    };
  }
  function closeModal() { $modal.classList.add("hidden"); $modal.innerHTML = ""; }
  $modal.addEventListener("click", function (e) { if (e.target === $modal) closeModal(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeModal(); });

  api("/api/info").then(function (i) { document.getElementById("foot").textContent = i.name + " " + i.version + " · local only · " + i.root; }).catch(function () {});
  // shared with engine.js (ledger, bank, VAT, payroll, filings, approvals pages)
  window.Folionyx = { routes: routes, route: route, api: api, esc: esc, md: md, closeModal: closeModal, modal: $modal, main: $main, iso: iso, fmtDate: fmtDate };
  // auth.js (loaded last) checks sign-in and then starts the router; fall back if it is missing
  document.addEventListener("DOMContentLoaded", function () {
    if (!document.querySelector('script[src="/static/auth.js"]')) route();
  }, {once: true});
})();
