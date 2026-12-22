(function ({ routes, main }) {
  routes["hmrc-updates"] = function () {
    main.innerHTML = `<h1>HMRC updates</h1>
      <section class="card">
        <h2>Self Assessment and Making Tax Digital</h2>
        <p>Check public guidance and developer notices from GOV.UK and GitHub.
        No client details are sent. These dates describe publications, not filing deadlines.</p>
        <button type="button" class="btn" id="check-hmrc">Check public updates</button>
        <div id="hmrc-results" aria-live="polite" role="status"></div>
        <p><a href="https://www.gov.uk/self-assessment-tax-returns" target="_blank" rel="noreferrer">Self Assessment guide</a> ·
        <a href="https://github.com/hmrc/income-tax-mtd-changelog#readme" target="_blank" rel="noreferrer">Full software changelog</a></p>
      </section>`;
    const button = main.querySelector("#check-hmrc");
    const out = main.querySelector("#hmrc-results");
    function line(tag, value) {
      const item = document.createElement(tag);
      item.textContent = value;
      out.appendChild(item);
    }
    button.onclick = async () => {
      button.disabled = true;
      out.textContent = "Checking both sources…";
      try {
        const {guide, releases} = await import("/static/hmrc-public.mjs");
        const results = await Promise.allSettled(["guide","changes"].map(async key => {
          const response = await fetch("/api/hmrc-public/" + key, {
            headers: {"X-Folionyx":"1"}, cache:"no-store", redirect:"error",
            signal:AbortSignal.timeout(12000)
          });
          if (!response.ok) throw Error("Source unavailable");
          return (key === "guide" ? guide : releases)(await response.text());
        }));
        if (!out.isConnected) return;
        out.textContent = "";
        line("p", "Checked " + new Date().toLocaleString("en-GB"));
        const [g, log] = results;
        line("p", g.status === "fulfilled" ? g.value.title + " · updated " + g.value.updated : "Guide unavailable. Use the GOV.UK link.");
        line("h3","Making Tax Digital · includes sandbox releases");
        if (log.status === "fulfilled") {
          for (const r of log.value) line("p", r.date + " · " + r.title + " — " + r.note);
        } else line("p","Updates unavailable. Use the full changelog.");
      } catch {
        out.textContent = "Unable to load updates. The official sources are linked below.";
      } finally { button.disabled = false; }
    };
  };
})(window.Folionyx);
