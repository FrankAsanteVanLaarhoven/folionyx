/* Folionyx sign-in and Account & security page: passwords, authenticator-app two-factor sign-in (TOTP),
   recovery codes, users and the MFA policy. Vanilla JS, no inline handlers (CSP). Loaded last; starts the router. */
(function () {
  "use strict";
  var F = window.Folionyx;
  if (!F) return;
  var esc = F.esc, routes = F.routes, $main = F.main;
  var state = { enabled: false, signed_in: false };
  var started = false;

  function call(path, body) {
    return F.api(path, { method: "POST", headers: { "Content-Type": "application/json", "X-Folionyx": "1" }, body: JSON.stringify(body || {}) });
  }
  function el(id) { return document.getElementById(id); }
  function v(id) { var e = el(id); return e ? (e.type === "checkbox" ? e.checked : e.value.trim()) : ""; }
  function on(id, ev, fn) { var e = el(id); if (e) e.addEventListener(ev, fn); }
  function note(id, text, ok) { var e = el(id); if (e) e.innerHTML = '<div class="' + (ok ? "okmsg" : "err") + '">' + esc(text) + "</div>"; }
  function refresh() { return F.api("/api/auth/status").then(function (s) { state = s; paintFoot(); return s; }); }
  function paintFoot() {
    var f = el("auth-who");
    if (!f) { f = document.createElement("div"); f.id = "auth-who"; f.className = "foot"; var side = document.querySelector(".sidebar"); if (side) side.appendChild(f); }
    f.innerHTML = state.signed_in ? "Signed in: " + esc(state.user.display_name) + (state.session_mfa ? " · 2FA ✓" : " · no 2FA") + ' · <a href="#/account">Account</a>'
      : (state.enabled ? "Not signed in" : '<a href="#/account">Set up sign-in &amp; 2FA</a>');
    if (state.signed_in) localStorage.setItem("folionyx:who", state.user.display_name);
  }
  function start() { if (!started) { started = true; } F.route(); }

  // 401 from any API call while accounts are on -> back to the sign-in screen
  var _fetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    return _fetch(input, init).then(function (r) {
      var u = typeof input === "string" ? input : (input && input.url) || "";
      if (r.status === 401 && u.indexOf("/api/") === 0 && u.indexOf("/api/auth/") !== 0) { refresh().then(function (s) { if (s.enabled && !s.signed_in) signIn(); }); }
      return r;
    });
  };
  // the client bar's "Your name" box shows the signed-in person and cannot be edited
  new MutationObserver(function () {
    var w = el("cb-who");
    if (w && state.signed_in && !w.readOnly) { w.value = state.user.display_name; w.readOnly = true; w.title = "Signed in as " + state.user.username; }
  }).observe($main, { childList: true, subtree: true });

  // ---------- sign-in ----------
  function signIn() {
    $main.innerHTML = '<div class="card" style="max-width:420px;margin:40px auto"><h2>Sign in to Folionyx</h2>' +
      '<div class="field"><label for="si-u">Username</label><input id="si-u" autocomplete="username"></div>' +
      '<div class="field"><label for="si-p">Password</label><input id="si-p" type="password" autocomplete="current-password"></div>' +
      '<div class="row"><button class="btn primary" id="si-go">Sign in</button></div><div id="si-msg"></div></div>';
    el("si-u").focus();
    function go() {
      call("/api/auth/login", { username: v("si-u"), password: el("si-p").value }).then(function (r) {
        if (r.mfa_required) return code(r.challenge);
        return refresh().then(function () { location.hash = r.enrolment_required ? "#/account" : (location.hash || "#/dashboard"); start(); });
      }).catch(function (e) { note("si-msg", e.message); });
    }
    on("si-go", "click", go);
    on("si-p", "keydown", function (e) { if (e.key === "Enter") go(); });
  }
  function code(challenge) {
    $main.innerHTML = '<div class="card" style="max-width:420px;margin:40px auto"><h2>Two-factor sign-in</h2>' +
      '<p class="muted">Enter the 6-digit code from your authenticator app.</p>' +
      '<div class="field"><label for="si-c">Code</label><input id="si-c" inputmode="numeric" autocomplete="one-time-code" maxlength="7"></div>' +
      '<details><summary>Lost your phone? Use a recovery code</summary><div class="field"><label for="si-r">Recovery code</label><input id="si-r" placeholder="abcde-fghjk"></div></details>' +
      '<div class="row"><button class="btn primary" id="si-go">Verify</button></div><div id="si-msg"></div></div>';
    el("si-c").focus();
    function go() {
      var body = { challenge: challenge };
      if (v("si-r")) body.recovery_code = v("si-r"); else body.code = v("si-c");
      call("/api/auth/mfa", body).then(function (r) {
        if (body.recovery_code) alert("Recovery code used. " + r.recovery_codes_left + " left. Create new codes under Account & security if you are running low.");
        return refresh().then(start);
      }).catch(function (e) { note("si-msg", e.message); });
    }
    on("si-go", "click", go);
    on("si-c", "keydown", function (e) { if (e.key === "Enter") go(); });
  }

  // ---------- Account & security ----------
  function codesBox(codes) {
    var txt = "Folionyx recovery codes for " + (state.user ? state.user.username : "") + "\nEach code works once.\n\n" + codes.join("\n") + "\n";
    var url = URL.createObjectURL(new Blob([txt], { type: "text/plain" }));
    return '<div class="card"><h3>Your recovery codes</h3><p>Save these somewhere safe (a password manager or printed). Each works once if you lose your authenticator. <strong>They are shown only now.</strong></p>' +
      '<pre class="code">' + esc(codes.join("\n")) + '</pre><div class="row"><a class="btn" download="folionyx-recovery-codes.txt" href="' + url + '">Download .txt</a><button class="btn primary" id="rc-done">I have saved them</button></div></div>';
  }
  routes.account = function () {
    return refresh().then(function (s) {
      var h = '<h1>Account &amp; security</h1><p class="sub">Sign-in, two-factor authentication (authenticator app) and who may approve or submit filings.</p><div id="ac-msg"></div>';
      if (!s.enabled) {
        $main.innerHTML = h + '<div class="card"><h2>Turn on sign-in</h2><p>Folionyx is running without accounts, so HMRC receives no two-factor information (Gov-Client-Multi-Factor). Create the first account: it becomes the admin and can approve and submit filings, so it must set up an authenticator app straight after.</p><div class="form-grid">' +
          '<div class="field"><label for="b-u">Username</label><input id="b-u" autocomplete="username"></div>' +
          '<div class="field"><label for="b-n">Full name (recorded in audit trails)</label><input id="b-n"></div>' +
          '<div class="field"><label for="b-p">Password (12+ characters)</label><input id="b-p" type="password" autocomplete="new-password"></div>' +
          '<div class="field"><label for="b-p2">Repeat password</label><input id="b-p2" type="password" autocomplete="new-password"></div></div>' +
          '<div class="row"><button class="btn primary" id="b-go">Create account</button></div></div>';
        on("b-go", "click", function () {
          if (el("b-p").value !== el("b-p2").value) return note("ac-msg", "The passwords do not match.");
          if (!confirm("Create the first Folionyx account? From then on everyone must sign in.")) return;
          call("/api/auth/bootstrap", { username: v("b-u"), display_name: v("b-n"), password: el("b-p").value }).then(function () { F.route(); }).catch(function (e) { note("ac-msg", e.message); });
        });
        return;
      }
      var u = s.user;
      h += '<div class="card"><h2>' + esc(u.display_name) + ' <span class="muted">(' + esc(u.username) + ")</span></h2><p>Roles: " + u.roles.map(esc).join(", ") +
        "</p><p>This session: " + (s.session_mfa ? "two-factor verified (" + esc(s.session_mfa_type) + ")" : "password only") + '</p><div class="row"><button class="btn" id="ac-out">Sign out</button></div></div>';
      if (s.needs_enrolment) h += '<div class="card"><p class="err">Your roles let you approve or submit HMRC / Companies House filings, so two-factor sign-in is required before you can do that. Set it up below.</p></div>';
      h += '<div class="card"><h2>Two-factor sign-in (authenticator app)</h2><div id="mfa"></div></div>';
      h += '<div class="card"><h2>Password</h2><div class="form-grid"><div class="field"><label for="pw-o">Current password</label><input id="pw-o" type="password" autocomplete="current-password"></div><div class="field"><label for="pw-n">New password (12+)</label><input id="pw-n" type="password" autocomplete="new-password"></div></div><div class="row"><button class="btn" id="pw-go">Change password</button></div><div id="pw-msg"></div></div>';
      if (u.roles.indexOf("admin") >= 0) h += '<div class="card"><h2>Users and policy (admin)</h2><div id="adm"></div></div>';
      $main.innerHTML = h;
      on("ac-out", "click", function () { call("/api/auth/logout").then(refresh).then(function () { signIn(); }); });
      on("pw-go", "click", function () { call("/api/auth/password", { current: el("pw-o").value, "new": el("pw-n").value }).then(function () { note("pw-msg", "Password changed.", true); }).catch(function (e) { note("pw-msg", e.message); }); });
      mfaPanel(s);
      if (u.roles.indexOf("admin") >= 0) adminPanel(s);
    });
  };
  function mfaPanel(s) {
    var box = el("mfa"), u = s.user;
    if (!u.mfa_enabled) {
      box.innerHTML = '<p>Use Google Authenticator, Microsoft Authenticator, 1Password, Authy or any app that supports TOTP codes.</p><div class="row"><button class="btn primary" id="en-go">Set up authenticator app</button></div><div id="en"></div>';
      on("en-go", "click", function () {
        call("/api/auth/enrol/begin").then(function (r) {
          el("en-go").disabled = true;
          el("en").innerHTML = '<ol><li>In your authenticator app choose <em>Add account</em> → <em>Scan a QR code</em> and scan this code:<div style="margin:12px 0" id="en-qr"></div></li>' +
            '<li>Can\'t scan? Choose <em>Enter a setup key</em>: account <strong>' + esc(r.account) + "</strong>, key <code>" + esc(r.manual_key) + "</code>, time-based, 6 digits, 30 seconds." +
            '<details><summary>otpauth link</summary><code style="word-break:break-all">' + esc(r.otpauth_uri) + "</code></details></li>" +
            '<li>Enter the 6-digit code the app shows to finish:</li></ol><div class="field" style="max-width:220px"><input id="en-c" inputmode="numeric" autocomplete="one-time-code" maxlength="7"></div>' +
            '<div class="row"><button class="btn primary" id="en-ok">Turn on two-factor sign-in</button></div><div id="en-msg"></div>';
          el("en-qr").innerHTML = r.qr_svg;   // SVG generated by the local server (paths only)
          el("en-c").focus();
          on("en-ok", "click", function () {
            call("/api/auth/enrol/confirm", { code: v("en-c") }).then(function (x) {
              box.innerHTML = '<div class="okmsg">Two-factor sign-in is on. Folionyx now sends HMRC a Gov-Client-Multi-Factor header (type TOTP) with your filings.</div>' + codesBox(x.recovery_codes);
              on("rc-done", "click", function () { F.route(); });
            }).catch(function (e) { note("en-msg", e.message); });
          });
        }).catch(function (e) { note("ac-msg", e.message); });
      });
      return;
    }
    box.innerHTML = '<p class="okmsg">On since ' + esc(u.mfa_enrolled_at) + ". Recovery codes left: " + u.recovery_codes_left + ".</p>" +
      '<div class="field" style="max-width:220px"><label for="mf-c">Current authenticator code (to make a change)</label><input id="mf-c" inputmode="numeric" maxlength="7"></div>' +
      '<div class="row"><button class="btn" id="mf-rc">New recovery codes</button>' + (s.mfa_required ? "" : '<button class="btn" id="mf-off">Turn off two-factor sign-in</button>') + '</div><div id="mf-msg"></div>' +
      (s.mfa_required ? '<p class="muted">Two-factor sign-in cannot be turned off while your account can approve or submit filings.</p>' : "");
    on("mf-rc", "click", function () { call("/api/auth/recovery/regenerate", { code: v("mf-c") }).then(function (x) { box.innerHTML = codesBox(x.recovery_codes); on("rc-done", "click", function () { F.route(); }); }).catch(function (e) { note("mf-msg", e.message); }); });
    on("mf-off", "click", function () { if (!confirm("Turn off two-factor sign-in?")) return; call("/api/auth/mfa/disable", { code: v("mf-c") }).then(function () { F.route(); }).catch(function (e) { note("mf-msg", e.message); }); });
  }
  function adminPanel(s) {
    var box = el("adm");
    call("/api/auth/users").then(function (r) {
      var roles = ["admin", "preparer", "approver", "submitter"];
      box.innerHTML = '<label><input type="checkbox" id="pol"' + (s.policy.mfa_required_for_filing_roles ? " checked" : "") + "> Require two-factor sign-in for anyone who can approve or submit HMRC / Companies House filings (recommended)</label>" +
        '<table class="t"><thead><tr><th>User</th><th>Name</th><th>Roles</th><th>2FA</th><th></th></tr></thead><tbody>' + r.users.map(function (x) {
          return "<tr><td>" + esc(x.username) + "</td><td>" + esc(x.display_name) + "</td><td>" + roles.map(function (ro) { return '<label style="margin-right:8px"><input type="checkbox" data-u="' + esc(x.username) + '" data-r="' + ro + '"' + (x.roles.indexOf(ro) >= 0 ? " checked" : "") + "> " + ro + "</label>"; }).join("") +
            "</td><td>" + (x.mfa_enabled ? "on" : "off") + '</td><td><button class="btn" data-reset="' + esc(x.username) + '">Reset 2FA</button></td></tr>';
        }).join("") + "</tbody></table>" +
        '<h3>Add a user</h3><div class="form-grid"><div class="field"><label for="nu-u">Username</label><input id="nu-u"></div><div class="field"><label for="nu-n">Full name</label><input id="nu-n"></div><div class="field"><label for="nu-p">Temporary password (12+)</label><input id="nu-p" type="password" autocomplete="new-password"></div></div>' +
        "<div>" + roles.map(function (ro) { return '<label style="margin-right:12px"><input type="checkbox" id="nu-r-' + ro + '"' + (ro === "preparer" ? " checked" : "") + "> " + ro + "</label>"; }).join("") + '</div><div class="row"><button class="btn primary" id="nu-go">Add user</button></div><div id="adm-msg"></div>';
      on("pol", "change", function (e) { call("/api/auth/policy", { mfa_required_for_filing_roles: e.target.checked }).then(function () { note("adm-msg", "Policy saved.", true); }).catch(function (x) { note("adm-msg", x.message); }); });
      Array.prototype.forEach.call(box.querySelectorAll("input[data-u]"), function (cb) {
        cb.addEventListener("change", function () {
          var un = cb.getAttribute("data-u"), list = Array.prototype.filter.call(box.querySelectorAll('input[data-u="' + un + '"]'), function (c) { return c.checked; }).map(function (c) { return c.getAttribute("data-r"); });
          call("/api/auth/users/roles", { username: un, roles: list }).then(function () { note("adm-msg", "Roles saved for " + un + ".", true); }).catch(function (x) { note("adm-msg", x.message); });
        });
      });
      Array.prototype.forEach.call(box.querySelectorAll("button[data-reset]"), function (b) {
        b.addEventListener("click", function () { var un = b.getAttribute("data-reset"); if (!confirm("Reset two-factor sign-in for " + un + "? They will have to set it up again.")) return; call("/api/auth/users/reset-mfa", { username: un }).then(function () { F.route(); }).catch(function (x) { note("adm-msg", x.message); }); });
      });
      on("nu-go", "click", function () {
        call("/api/auth/users/create", { username: v("nu-u"), display_name: v("nu-n"), password: el("nu-p").value, roles: roles.filter(function (ro) { return v("nu-r-" + ro); }) })
          .then(function () { F.route(); }).catch(function (x) { note("adm-msg", x.message); });
      });
    }).catch(function (e) { box.innerHTML = '<p class="err">' + esc(e.message) + "</p>"; });
  }

  // nav link
  var nav = el("nav");
  if (nav && !nav.querySelector('[data-route="account"]')) {
    var a = document.createElement("a"); a.href = "#/account"; a.setAttribute("data-route", "account"); a.innerHTML = '<span class="ico">🔒</span>Account &amp; security'; nav.appendChild(a);
  }
  window.FolionyxAuth = { status: function () { return state; }, refresh: refresh };
  refresh().then(function (s) { if (s.enabled && !s.signed_in) signIn(); else start(); }).catch(function () { start(); });
})();
