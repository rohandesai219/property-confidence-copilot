/* "Check a flat": any society in the (demo) registered-sales feed, with flats saved on this device. */
(() => {
  const LS = "pcc.myflats.v1";
  const CHECK_LINE = "Compare any flat's asking price with registered sales in its society";
  const load = () => { try { return JSON.parse(localStorage.getItem(LS) || "[]"); } catch { return []; } };
  const save = (list) => { try { localStorage.setItem(LS, JSON.stringify(list.slice(0, 20))); return true; } catch { return false; } };
  const money = (n) => (n >= 1e7 ? `₹${(n / 1e7).toFixed(2)} crore` : `₹${(n / 1e5).toFixed(1)} lakh`);
  const gapText = (f) => f.gap_vs_max_pct == null ? "not enough registered sales"
    : f.gap_vs_max_pct === 0 ? "level with the highest sale"
    : `${Math.abs(f.gap_vs_max_pct)}% ${f.gap_vs_max_pct > 0 ? "above" : "below"} the highest sale`;

  // header line follows the active tab
  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
    $("#caseLine").textContent = b.dataset.tab === "check" ? CHECK_LINE : (window.CASE_LINE || "");
  }));
  $("#caseLine").textContent = CHECK_LINE;

  fetch("/api/societies").then((r) => r.json()).then((d) => {
    $("#society").innerHTML = `<option value="">Choose a society…</option>` + d.societies
      .map((s) => `<option value="${esc(s.society)}">${esc(s.society)} · ${esc(s.locality)} (${s.sales} sales)</option>`).join("");
  }).catch(() => { $("#society").innerHTML = `<option value="">Couldn't load societies</option>`; });

  async function run(input, remember = true) {
    const out = $("#checkResult");
    out.innerHTML = `<div class="msg bot"><p class="typing">Pulling registered sales…</p></div>`;
    try {
      const res = await fetch("/api/check", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input) });
      const data = await res.json();
      out.innerHTML = "";
      if (!res.ok) { out.innerHTML = `<div class="msg bot"><p>${esc(data.error || "Something went wrong.")}</p></div>`; return; }
      renderAnswer(data, out);
      if (remember) keep(data.summary);
      out.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch {
      out.innerHTML = `<div class="msg bot"><p>Couldn't reach the server. Please try again.</p></div>`;
    }
  }

  function keep(s) {
    const same = (x) => x.society === s.society && (x.flat || "") === (s.flat || "") && x.carpet_sqft === s.carpet_sqft;
    const list = [{ ...s, saved_at: new Date().toISOString() }, ...load().filter((x) => !same(x))];
    renderSaved(save(list) ? "" : "This browser isn't letting the page save flats.");
  }

  function renderSaved(note = "") {
    const list = load();
    const box = $("#myFlats");
    if (!list.length) {
      box.innerHTML = `<li class="muted">Flats you check are saved on this device, so you can come back to them.</li>`;
    } else {
      box.innerHTML = list.map((f, i) => `<li class="saved">
        <div><div class="t">${esc(f.flat ? f.flat + ", " : "")}${esc(f.society)}</div>
        <div class="d">${f.carpet_sqft} sq ft · asking ${money(f.asking_inr)} · ${gapText(f)}</div></div>
        <div class="acts"><button class="again" data-i="${i}">Check again</button><button class="del" data-i="${i}" aria-label="Remove this flat">Remove</button></div></li>`).join("");
      box.querySelectorAll(".again").forEach((b) => (b.onclick = () => {
        const f = load()[+b.dataset.i];
        fill(f);
        run({ society: f.society, flat: f.flat, carpet_sqft: f.carpet_sqft, asking_inr: f.asking_inr });
      }));
      box.querySelectorAll(".del").forEach((b) => (b.onclick = () => { const l = load(); l.splice(+b.dataset.i, 1); save(l); renderSaved(); }));
    }
    $("#saveNote").textContent = note;
  }

  function fill(f) {
    $("#society").value = f.society;
    $("#flat").value = f.flat || "";
    $("#carpet").value = f.carpet_sqft;
    $("#ask").value = +(f.asking_inr / 1e5).toFixed(2);
  }

  $("#checkForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const lakhVal = parseFloat($("#ask").value);
    run({ society: $("#society").value, flat: $("#flat").value.trim(), carpet_sqft: parseFloat($("#carpet").value), asking_inr: Math.round(lakhVal * 1e5) });
  });
  $("#example").onclick = () => fill({ society: "Nilgiri CHS", flat: "B-702", carpet_sqft: 540, asking_inr: 13800000 });

  renderSaved();
})();
