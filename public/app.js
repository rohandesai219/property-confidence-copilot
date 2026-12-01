const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const sdate = (iso) => { const [y, m, d] = String(iso).split("-"); return `${+d} ${MON[+m - 1]} ${y.slice(2)}`; };
const inr = (n) => "₹" + Math.round(n).toLocaleString("en-IN");

const SUGGESTIONS = [
  "Asking ₹1.38 crore for B-702; how does it compare with registered sales?",
  "Is the seller the owner of B-702?",
  "Has the seller's home loan been closed?",
  "Broker says 750 sq ft. What is the per-sq-ft rate?",
  "Is the title clear?",
  "What's still open before I pay the token?",
  "Blurred Marathi Index II: is it flat 801 or 901?",
  "Is this flat okay?",
];
const OPTION_QUERIES = {
  "Price check": "Asking ₹1.38 crore for B-702; how does it compare with registered sales?",
  "Seller papers": "Does the seller have the legal right to sell?",
  "Open items": "What's still open before I pay the token?",
};

let REPORT = null;

/* ---------------- tabs ---------------- */
document.querySelectorAll(".tabs button").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach((x) => x.setAttribute("aria-selected", x === b));
    document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + b.dataset.tab));
    window.scrollTo(0, 0);
  })
);

/* ---------------- source sheet ---------------- */
function openSource(key, src) {
  $("#sheetTitle").textContent = src?.kind === "sale" ? `Registered sale ${key}` : src?.kind === "case" ? "Your input" : `${key}${src?.title ? " · " + src.title : ""}`;
  let html = "";
  if (!src) html = `<p class="muted">Source not available.</p>`;
  else if (src.kind === "sale")
    html = `<table class="comps"><tbody>
      <tr><th>Society</th><td>${esc(src.society)}</td></tr><tr><th>Flat</th><td>${esc(src.flat)}</td></tr>
      <tr><th>Carpet area</th><td>${src.carpet_sqft} sq ft</td></tr><tr><th>Registered price</th><td>${inr(src.price_inr)}</td></tr>
      <tr><th>Rate</th><td>${inr(src.rate_psf)}/sq ft (computed in SQL)</td></tr>
      <tr><th>Registered on</th><td>${esc(src.reg_date)} · ${esc(src.sro)}</td></tr></tbody></table>
      <p class="note">Synthetic demo row shaped like an Index II-derived feed.</p>`;
  else if (src.kind === "case") html = `<p>${esc(src.text)}</p>`;
  else
    html = `<p class="note">Page ${src.page}${src.ocr_confidence != null ? ` · OCR confidence ${src.ocr_confidence}` : ""}</p>
      <div class="page${src.ocr_confidence < 0.8 ? " low" : ""}">${esc(src.text)}</div>
      ${(src.flags || []).map((f) => `<p class="note">⚠ ${esc(f)}</p>`).join("")}`;
  $("#sheetBody").innerHTML = html;
  $("#sheet").hidden = false;
}
$("#sheetClose").onclick = () => ($("#sheet").hidden = true);
$("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") $("#sheet").hidden = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#sheet").hidden = true; });

/* ---------------- chat ---------------- */
function addMsg(html, who, target) {
  const d = document.createElement("div");
  d.className = `msg ${who}`;
  d.innerHTML = html;
  (target || $("#thread")).appendChild(d);
  d.scrollIntoView({ behavior: "smooth", block: "end" });
  return d;
}

function renderAnswer(r, target) {
  const order = [];
  const chip = (c) => {
    if (!c) return "";
    if (!order.includes(c)) order.push(c);
    return `<button class="chip" data-cite="${esc(c)}" title="${esc(c)}">${esc(c)}</button>`;
  };
  const list = (title, items) => (items && items.length ? `<div class="sec"><h4>${title}</h4><ul>${items.map((x) => `<li>${x}</li>`).join("")}</ul></div>` : "");
  let html = `<span class="pill ${esc(r.state.split(" ")[0])}">${esc(r.state)}</span><p>${esc(r.answer)}</p>`;
  if (r.table && r.table.length) {
    html += `<div class="sec"><h4>Registered same-society sales</h4><table class="comps"><thead><tr><th>Flat</th><th class="num">Carpet</th><th class="num">₹/sq ft</th><th>Date</th></tr></thead><tbody>${r.table
      .map((t) => `<tr><td><button class="chip" data-cite="${esc(t.reg_no)}" title="${esc(t.reg_no)}">${esc(t.flat)}</button></td><td class="num">${t.carpet_sqft}</td><td class="num">${t.rate_psf.toLocaleString("en-IN")}</td><td>${sdate(t.reg_date)}</td></tr>`)
      .join("")}</tbody></table></div>`;
  }
  const ev = (r.evidence || []).filter((e) => !(r.table && r.table.some((t) => t.reg_no === e.cite)));
  html += list("Evidence", ev.map((e) => esc(e.text) + chip(e.cite)));
  html += list("Still open", (r.still_open || []).map(esc));
  if (r.options) html += `<div class="options">${r.options.map((o) => `<button data-q="${esc(OPTION_QUERIES[o] || o)}">${esc(o)}</button>`).join("")}</div>`;
  if (r.state !== "Clarifying question" && r.state !== "Out of scope") {
    html += `<div class="sec"><h4>Next step</h4><p>${esc(r.next_step)}</p></div>
      <p class="lawyer ${r.lawyer_review ? "yes" : ""}">Lawyer review needed: ${r.lawyer_review ? "Yes" : "No"}${r.lawyer_review ? ` · <a href="#" data-brief>Open lawyer brief</a>` : ""}</p>
      <details class="footer"><summary>Checked / Not checked</summary>${list("Checked", (r.checked || []).map(esc))}${list("Not checked", (r.not_checked || []).map(esc))}</details>`;
  } else html += `<p class="muted" style="margin-top:8px">${esc(r.next_step)}</p>`;
  html += `<div class="asof">Information as of: ${esc(r.info_as_of)} · ${esc(r.trace?.model || "")}</div>`;
  const el = addMsg(html, "bot", target);
  el.querySelectorAll(".chip").forEach((b) => (b.onclick = () => openSource(b.dataset.cite, r.sources[b.dataset.cite])));
  el.querySelectorAll(".options button").forEach((b) => (b.onclick = () => ask(b.dataset.q)));
  const br = el.querySelector("[data-brief]");
  if (br) br.onclick = (e) => { e.preventDefault(); showBrief(); };
}

async function ask(q) {
  q = (q || "").trim();
  if (!q) return;
  addMsg(`<p>${esc(q)}</p>`, "user");
  const t = addMsg(`<p class="typing">Checking registered records and your papers…</p>`, "bot");
  try {
    const res = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q }) });
    const data = await res.json();
    t.remove();
    if (!res.ok) return addMsg(`<p>${esc(data.error || "Something went wrong.")}</p>`, "bot");
    renderAnswer(data);
  } catch (e) {
    t.remove();
    addMsg(`<p>Couldn't reach the server. Please try again.</p>`, "bot");
  }
}

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("#q").value;
  $("#q").value = "";
  ask(q);
});
$("#suggest").innerHTML = SUGGESTIONS.map((s) => `<button>${esc(s)}</button>`).join("");
$("#suggest").querySelectorAll("button").forEach((b) => (b.onclick = () => ask(b.textContent)));

function showBrief() {
  if (!REPORT) return;
  $("#sheetTitle").textContent = "Lawyer brief (facts only)";
  $("#sheetBody").innerHTML = `<pre class="brief">${esc(REPORT.brief)}</pre><button class="btn" id="copyBrief">Copy brief</button>`;
  $("#copyBrief").onclick = async () => { try { await navigator.clipboard.writeText(REPORT.brief); $("#copyBrief").textContent = "Copied"; } catch { /* clipboard blocked */ } };
  $("#sheet").hidden = false;
}

/* ---------------- report ---------------- */
function stripChart(p) {
  const rates = p.rows.map((r) => r.rate_psf).concat(p.asking_rate ? [p.asking_rate] : []);
  const lo = Math.min(...rates) * 0.98, hi = Math.max(...rates) * 1.02;
  const W = 600, x = (v) => 20 + ((v - lo) / (hi - lo)) * (W - 40);
  const dots = p.rows.map((r) => `<circle cx="${x(r.rate_psf)}" cy="40" r="7" fill="#2f7a4f" fill-opacity=".85"><title>${r.flat}: ₹${r.rate_psf.toLocaleString("en-IN")}/sq ft</title></circle>`).join("");
  const ask = p.asking_rate ? `<line x1="${x(p.asking_rate)}" x2="${x(p.asking_rate)}" y1="18" y2="62" stroke="#9a5b00" stroke-width="3"/><text x="${x(p.asking_rate)}" y="84" text-anchor="end" font-size="13" fill="#9a5b00" font-weight="700">Asking ₹${p.asking_rate.toLocaleString("en-IN")}</text>` : "";
  return `<svg class="strip" viewBox="0 0 ${W} 92" role="img" aria-label="Per sq ft rates of registered sales vs asking">
    <line x1="20" x2="${W - 20}" y1="40" y2="40" stroke="#e4ded1" stroke-width="2"/>${dots}${ask}
    <text x="${x(p.min_rate)}" y="84" font-size="12" fill="#7a847f">₹${p.min_rate.toLocaleString("en-IN")}</text></svg>`;
}

function renderReport(r) {
  REPORT = r;
  const p = r.price;
  window.CASE_LINE = `Sample case: ${r.case.flat}, ${r.case.society} · ${r.case.location} · asking ${r.asking_display}`;
  if (!document.querySelector('.tabs [data-tab="check"][aria-selected="true"]')) $("#caseLine").textContent = window.CASE_LINE;
  const quarantined = new Set(r.quarantined.map((c) => c.split("-").slice(0, 2).join("-")));
  const chainHtml = r.chain
    .map((l) => `<li class="${l.status}"><div class="t">${l.status === "found" ? esc(l.date) : "Missing link"}: ${esc(l.from)} → ${esc(l.to)}</div>
      <div class="d">${l.reg_no ? "Reg. No. " + esc(l.reg_no) + " · " : ""}${esc(l.cite || "")} ${esc(l.note || "")}</div></li>`)
    .join("") +
    `<li class="mismatch"><div class="t">Share certificate member: ${esc(r.member_on_record.name)}</div><div class="d">${esc(r.member_on_record.cite)} · does not match current seller ${esc(r.current_seller.name)} (${esc(r.current_seller.cite)})</div></li>`;
  $("#report").innerHTML = `
    ${r.stale ? `<div class="stale">Sales extract is ${r.extract_age_days} days old (over 10). New registrations may be missing.</div>` : ""}
    <div class="card"><h2>Price vs registered same-society sales</h2>
      <div class="kpis">
        <div class="kpi"><div class="l">Asking (carpet)</div><div class="v warn">${inr(p.asking_rate)}/sq ft</div></div>
        <div class="kpi"><div class="l">Registered range (${p.count} sales, ${p.window_months} mo)</div><div class="v">${inr(p.min_rate)}–${p.max_rate.toLocaleString("en-IN")}</div></div>
        <div class="kpi"><div class="l">Above highest registered</div><div class="v warn">${p.gap_vs_max_pct}%</div></div>
        <div class="kpi"><div class="l">Gap at highest rate</div><div class="v">${inr(p.gap_to_max_inr)}</div></div>
      </div>
      ${stripChart(p)}
      <div class="tablewrap"><table class="comps"><thead><tr><th>Flat</th><th class="num">Carpet</th><th class="num">Price</th><th class="num">₹/sq ft</th><th>Reg. No.</th><th>Date</th></tr></thead><tbody>
      ${p.rows.map((x) => `<tr><td>${esc(x.flat)}</td><td class="num">${x.carpet_sqft}</td><td class="num">${inr(x.price_inr)}</td><td class="num">${x.rate_psf.toLocaleString("en-IN")}</td><td>${esc(x.reg_no)}</td><td>${sdate(x.reg_date)}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="note">Rates and gaps are computed in SQL/Python, not by the AI. This is a comparison, not a valuation. Information as of ${esc(r.info_as_of)}.</p>
    </div>
    <div class="card"><h2>Ownership chain</h2><ul class="chain">${chainHtml}</ul>
      <p class="note">Facts only. A title opinion has to come from a qualified property lawyer.</p></div>
    <div class="card"><h2>Document checklist (16 items)</h2><ul class="check">
      ${r.checklist.map((c) => `<li><span class="tag ${c.status}">${c.status}</span><span>${esc(c.item)} <span class="owner">· ${esc(c.owner)}${c.cite ? " · " + esc(c.cite) : ""}</span></span></li>`).join("")}
    </ul></div>
    <div class="card"><h2>Uploaded papers</h2>
      ${r.documents.map((d) => `<div class="doc"><div class="h">${esc(d.id)} · ${esc(d.title)} <span class="owner">(${esc(d.language)})</span></div>
        ${d.pages.map((pg) => { const q = quarantined.has(`${d.id}-p${pg.page}`); return `<div class="page ${pg.ocr_confidence < 0.8 ? "low" : ""} ${q ? "quarantine" : ""}">
          <div class="meta">Page ${pg.page} · OCR ${pg.ocr_confidence}${q ? " · ⚠ instruction-like text detected: treated as data, never sent to the model" : ""}${pg.flags.length ? " · ⚠ " + esc(pg.flags.join("; ")) : ""}</div>${esc(pg.text)}</div>`; }).join("")}
      </div>`).join("")}
    </div>
    <div class="card"><h2>Lawyer brief</h2><pre class="brief">${esc(r.brief)}</pre><button class="btn" id="copyBrief2">Copy brief</button></div>`;
  $("#copyBrief2").onclick = async () => { try { await navigator.clipboard.writeText(r.brief); $("#copyBrief2").textContent = "Copied"; } catch { /* clipboard blocked */ } };
}

fetch("/api/report").then((r) => r.json()).then(renderReport).catch(() => ($("#report").innerHTML = `<p class="muted">Couldn't load the report.</p>`));
