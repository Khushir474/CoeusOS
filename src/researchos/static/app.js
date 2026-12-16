// ResearchOS page. Plain JS: Ask → Brief → Run/Answer → Report. Polls the run while it works.
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const DEPTH = { 1: "Quick", 2: "Standard", 3: "Deep", 4: "Max" };
const STEPS = ["researching", "comparing", "checking", "reviewing", "judging", "done"];
let cfg, mode = "research", files = [], runId = null, poll = null, last = null;

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.headers.get("content-type")?.includes("json") ? r.json() : r.text();
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const name = (m) => cfg.models.find((x) => x.id === m)?.name || m;

function show(view) {
  $$(".view").forEach((v) => v.classList.toggle("hidden", v.id !== `v-${view}`));
}

// ---------- Ask ----------
async function init() {
  cfg = await api("/api/config");
  const s = cfg.settings;
  $("#models").innerHTML = cfg.models.map((m) => `
    <button type="button" class="chip ${s.models.includes(m.id) && m.available ? "on" : ""}" data-model="${m.id}"
      ${m.available ? "" : "disabled title='Not installed — see README'"}>
      <span class="dot ${m.route}"></span>${esc(m.name)}<small>${m.route === "cli" ? "CLI" : m.route === "app" ? "Mac app" : "browser"}</small>
      ${m.quota_until > Date.now() / 1000 ? `<small class="quota" title="Its free allowance is used up; it can still be ticked but will fail until then">allowance resets ${new Date(m.quota_until * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</small>` : ""}</button>`).join("");
  $("#depth").value = s.depth;
  $("#outdir").textContent = s.outdir;
  setMode(s.mode);
  estimate();
  history();
  if (location.hash.startsWith("#run/")) openRun(location.hash.slice(5));
}

function ticked() { return $$("#models .chip.on").map((b) => b.dataset.model); }

function estimate() {
  const d = +$("#depth").value, n = ticked().length;
  const judges = ticked().filter((m) => cfg.models.find((x) => x.id === m).judge).length;
  const calls = 1 + n + 1 + (d >= 2 ? 1 : 0) + (d >= 3 ? judges : 0) + 1;
  const mins = { 1: "~2", 2: "~5", 3: "~10", 4: "20+" }[d];
  $("#depth-name").textContent = DEPTH[d];
  $("#estimate").textContent = `≈ ${calls} model calls · ${mins} min · $0 extra`;
}

function setMode(m) {
  mode = m;
  $$("#mode button").forEach((b) => b.classList.toggle("on", b.dataset.mode === m));
  $("#q").placeholder = m === "solve"
    ? "Describe the idea or problem. The models each design a solution, then they're compared and merged…"
    : "Ask a question. The models research it independently, then they're compared and checked…";
}

$("#models").addEventListener("click", (e) => {
  const b = e.target.closest(".chip");
  if (b && !b.disabled) { b.classList.toggle("on"); estimate(); }
});
$("#depth").addEventListener("input", estimate);
$("#mode").addEventListener("click", (e) => e.target.dataset.mode && setMode(e.target.dataset.mode));
$("#toggle-links").onclick = () => $("#links").classList.toggle("hidden");
$("#files").onchange = (e) => { files = [...files, ...e.target.files]; renderFiles(); };
function renderFiles() {
  $("#filelist").innerHTML = files.map((f, i) => `<span class="file">${esc(f.name)}<button type="button" data-i="${i}">×</button></span>`).join("");
}
$("#filelist").onclick = (e) => { if (e.target.dataset.i) { files.splice(+e.target.dataset.i, 1); renderFiles(); } };
$("#pick").onclick = async () => { const r = await post("/api/pick-folder"); if (r.path) $("#outdir").textContent = r.path; };
$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) $("#ask").requestSubmit(); });

$("#ask").onsubmit = async (e) => {
  e.preventDefault();
  $("#ask-error").textContent = "";
  if (ticked().length < 2) return ($("#ask-error").textContent = "Tick at least 2 models — one gives nothing to compare.");
  const fd = new FormData();
  fd.append("question", $("#q").value);
  fd.append("mode", mode);
  fd.append("depth", $("#depth").value);
  fd.append("models", JSON.stringify(ticked()));
  fd.append("outdir", $("#outdir").textContent);
  fd.append("links", $("#links").value);
  files.forEach((f) => fd.append("files", f));
  $("#go").disabled = true; $("#go").textContent = "…";
  try {
    const st = await api("/api/runs", { method: "POST", body: fd });
    if (st.status === "failed") throw new Error(st.error);
    showBrief(st);
    history();
  } catch (err) {
    $("#ask-error").textContent = err.message;
  } finally { $("#go").disabled = false; $("#go").textContent = "↑"; }
};

// ---------- Brief ----------
function showBrief(st) {
  runId = st.id;
  location.hash = `run/${st.id}`;
  const b = st.brief || {};
  $("#brief-title").textContent = b.title || st.question;
  $("#brief-judge").textContent = name(st.judge);
  $("#b-question").value = b.question || st.question;
  $("#b-goal").value = b.goal || "";
  $("#b-scope").value = typeof b.scope === "string" ? b.scope : JSON.stringify(b.scope || "");
  $("#b-criteria").value = (b.criteria || []).join("\n");
  $("#b-done").value = typeof b.done === "string" ? b.done : JSON.stringify(b.done || "");
  show("brief");
}
$("#start").onclick = async () => {
  const brief = { title: $("#brief-title").textContent, question: $("#b-question").value, goal: $("#b-goal").value,
    scope: $("#b-scope").value, criteria: $("#b-criteria").value.split("\n").map((s) => s.trim()).filter(Boolean), done: $("#b-done").value };
  await post(`/api/runs/${runId}/start`, { brief });
  openRun(runId);
};

// ---------- Run ----------
async function openRun(id) {
  runId = id;
  location.hash = `run/${id}`;
  clearInterval(poll);
  last = null;
  $("#answer").classList.add("hidden");
  $("#report-out").innerHTML = "";
  await refresh();
  if (last?.status === "brief_ready") return showBrief(last);
  show("run");
  poll = setInterval(refresh, 2000);
}

async function refresh() {
  let st;
  try { st = await api(`/api/runs/${runId}`); } catch (e) { return; }
  last = st;
  $("#run-mode").textContent = `${st.mode === "solve" ? "Solve" : "Research"} · depth ${st.depth} (${DEPTH[st.depth]})`;
  $("#run-title").textContent = st.title || st.question;
  $("#run-meta").innerHTML = `Project <b>${esc(st.tag || "—")}</b> · Judged by <b>${esc(name(st.judge))}</b> (rotating)` +
    (st.judge_switches?.length ? ` · judge switched to ${esc(name(st.judge_switches.at(-1).to))} during ${esc(st.judge_switches.at(-1).step)}` : "");
  const cur = STEPS.indexOf(st.status);
  $("#steps").innerHTML = STEPS.filter((s) => s !== "reviewing" || st.depth >= 3)
    .map((s) => `<li class="${STEPS.indexOf(s) < cur || st.status === "done" ? "past" : s === st.status ? "now" : ""}">${s}</li>`).join("");
  renderCards(st);
  renderPhase(st);
  $("#run-error").textContent = st.status === "failed" ? `Run failed: ${st.error}` : "";
  if (st.status === "done") {
    clearInterval(poll);
    renderAnswer(st);
    history();
  }
  if (st.status === "failed") clearInterval(poll);
}

// Live "what's happening now" line: step text + elapsed + typical duration. No fake percentages.
let phaseTimer;
function renderPhase(st) {
  const ph = st.phase, el = $("#phase");
  clearInterval(phaseTimer);
  if (!ph || !ph.text) return el.classList.add("hidden");
  const tick = () => {
    const s = Math.max(0, Math.round(Date.now() / 1000 - ph.since));
    el.innerHTML = `<span class="spin" aria-hidden="true"></span>${esc(ph.text)}…
      <span class="muted">${s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`}${ph.typical ? ` · usually ${esc(ph.typical)}` : ""}</span>`;
  };
  el.classList.remove("hidden");
  tick();
  phaseTimer = setInterval(tick, 1000);
}

function renderCards(st) {
  const open = document.activeElement?.closest?.(".card");
  if (open) return; // don't wipe a paste box while the user types
  $("#cards").innerHTML = Object.entries(st.models).map(([m, s]) => {
    const waiting = st.awaiting.includes(m);
    const secs = s.status === "running" && s.started ? Math.round(Date.now() / 1000 - s.started) : s.secs;
    return `<div class="card ${s.status}" data-model="${m}">
      <div class="card-top"><b>${esc(name(m))}</b><span class="status">${esc(s.status)}${secs ? ` · ${secs}s` : ""}${s.route === "paste" ? " · pasted" : ""}</span></div>
      ${/^https?:/.test(st.threads?.[m] || "") ? `<a class="chat-link" href="${esc(st.threads[m])}" target="_blank" rel="noopener">Open this project's ${esc(name(m))} chat ↗</a>` : ""}
      ${s.error && s.status !== "done" ? `<p class="err">${esc(s.error)}</p>` : ""}
      ${waiting ? `<div class="actions">
          <button data-act="retry">Retry</button>
          <button data-act="open">Open &amp; copy brief</button>
          <button data-act="skip">Skip</button>
        </div>
        <textarea placeholder="…or paste ${esc(name(m))}'s answer here" rows="3"></textarea>
        <button class="primary small" data-act="paste">Use pasted answer</button>` : ""}
    </div>`;
  }).join("");
}

$("#cards").addEventListener("click", async (e) => {
  const act = e.target.dataset.act;
  if (!act) return;
  const card = e.target.closest(".card"), m = card.dataset.model;
  if (act === "open") {
    const prompt = await api(`/api/runs/${runId}/prompt`);
    await navigator.clipboard.writeText(prompt);
    window.open(cfg.models.find((x) => x.id === m).web, "_blank");
    e.target.textContent = "Copied — paste it there";
    return;
  }
  const text = card.querySelector("textarea")?.value;
  if (act === "paste" && !text?.trim()) return;
  document.activeElement.blur();
  await post(`/api/runs/${runId}/models/${m}`, { action: act, text });
  refresh();
});

// ---------- Answer ----------
const badge = (m) => `<span class="badge b-${m}">${esc(name(m))}</span>`;
const STATUS_CLASS = { verified: "ok", supported: "ok", disputed: "warn", unconfirmed: "bad" };
const STATUS_TIP = {
  verified: "A source we fetched confirms it.",
  supported: "Credible, but rests on sources we didn't or couldn't check, or is only partly confirmed.",
  disputed: "Sources or models conflict on this.",
  unconfirmed: "No source we could check backs it. Not necessarily false — often the shop's page blocked our checker. Treat with care.",
};

function renderAnswer(st) {
  $("#answer").classList.remove("hidden");
  const v = st.verdict || {}, labels = st.labels || {}, src = st.sources || [];
  const who = (ls) => (ls || []).filter((L) => labels[L]).map((L) => badge(labels[L])).join("");
  const status = Object.fromEntries((v.claim_status || []).map((c) => [c.id, c.status]));

  $("#t-answer").innerHTML = `
    ${v.recommendation ? `<div class="callout"><span class="label">Recommendation · confidence ${esc(v.confidence || "?")}</span><p>${st.recommendation_html || esc(v.recommendation)}</p>
      ${v.confidence_reason ? `<p class="muted small">${esc(v.confidence_reason)}</p>` : ""}</div>` : ""}
    <div class="prose">${st.verdict_html || ""}</div>
    ${v.decision_matrix ? matrixTable(v.decision_matrix, labels) : ""}
    ${(v.disagreements || []).length ? `<h3>Where they disagree</h3>${v.disagreements.map((d) => `
      <div class="dis"><b>${esc(d.topic)}</b><ul>${(d.positions || []).map((p) => `<li>${who(p.labels)} ${esc(p.position)}</li>`).join("")}</ul>
      <p class="muted">${esc(d.assessment)}</p></div>`).join("")}` : ""}
    ${(v.what_would_change || []).length ? `<h3>What would change this</h3><ul>${v.what_would_change.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${(v.open_questions || []).length ? `<h3>Open questions</h3><ul>${v.open_questions.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${(v.scores || []).length ? `<h3>How each model did</h3><table><tr><th>Model</th><th>Score</th><th>Strengths</th><th>Weaknesses</th>${st.peer_ranking ? "<th>Peer rank</th>" : ""}</tr>
      ${v.scores.filter((s) => labels[s.label]).map((s) => `<tr><td>${badge(labels[s.label])}</td><td>${esc(s.score)}/10</td><td>${esc(s.strengths)}</td><td>${esc(s.weaknesses)}</td>
      ${st.peer_ranking ? `<td>${esc(st.peer_ranking[labels[s.label]] ?? "—")}</td>` : ""}</tr>`).join("")}</table>` : ""}`;

  $("#t-compare").innerHTML = `<div class="compare">${Object.keys(st.models).map((m) => {
    const h = (st.raw_html || {})[m], s = st.models[m];
    const why = s.status === "skipped" ? "Skipped — no answer to compare."
      : s.status === "failed" ? `Failed: ${esc(s.error || "no answer")}`
      : "No answer came back from this model.";
    return `<div class="col"><div class="col-head">${badge(m)}${m === st.judge ? `<span class="muted small"> · also this run's judge</span>` : ""}</div>
      ${h && h.trim() ? `<div class="prose small">${h}</div>` : `<p class="muted small">${why}</p>`}</div>`;
  }).join("")}</div>`;

  const ms = Object.values(labels);
  const claims = st.claims?.claims || [];
  $("#t-matrix").innerHTML = `<p class="muted small">● said it · ✕ contradicted it · blank: didn't address it</p>
    <p class="muted small legend">${Object.entries(STATUS_TIP).map(([k, t]) => `<span class="pill ${STATUS_CLASS[k]}">${k}</span> ${esc(t)}`).join("<br>")}</p>
    <table class="mx"><tr><th>Claim</th>${ms.map((m) => `<th>${badge(m)}</th>`).join("")}<th>Status</th></tr>
    ${claims.map((c) => {
      const by = Object.fromEntries(Object.entries(labels).map(([L, m]) => [m, (c.made_by || []).includes(L) ? "●" : (c.contradicted_by || []).includes(L) ? "✕" : ""]));
      return `<tr><td>${esc(c.text)}<div class="muted small">${esc(c.topic || "")}${(c.sources || []).length ? "" : " · no source given by any model"}</div></td>${ms.map((m) => `<td class="c">${by[m]}</td>`).join("")}
        <td>${pill(status[c.id])}</td></tr>`;
    }).join("")}</table>
    ${(st.claims?.gaps || []).length ? `<h3>Not covered by any model</h3><ul>${st.claims.gaps.map((g) => `<li>${esc(g)}</li>`).join("")}</ul>` : ""}`;

  $("#t-sources").innerHTML = `<ol class="srcs">${src.map((s) => `<li id="src-${s.n}" value="${s.n}">
    <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title || s.url)}</a>
    <div class="small">${(s.cited_by || []).map(badge).join("")}${s.found_by_check ? `<span class="badge">found by fact-check</span>` : ""}
    <span class="pill ${s.support?.includes("supports") ? "ok" : ["http_error", "unreachable"].includes(s.fetch) || s.support?.includes("contradicts") ? "bad" : ""}">
      ${esc(s.check || s.fetch)}</span></div></li>`).join("")}</ol>`;

  $("#t-log").innerHTML = `<button class="link" id="reveal">Show run folder in Finder</button>
    <pre class="log">${(st.events || []).map((e) => esc(JSON.stringify(e))).join("\n")}</pre>`;
  $("#reveal").onclick = () => post(`/api/runs/${runId}/reveal`);

  $("#followups").innerHTML = (st.followups_html || []).map((f) =>
    `<div class="fu"><p class="fq">${esc(f.q)}</p><div class="prose">${f.a}</div><p class="muted small">Answered by ${esc(name(f.by))}</p></div>`).join("");
  if (st.report) reportLinks();
}

function pill(raw) {
  const k = raw === "unsupported" ? "unconfirmed" : raw; // runs before 2026-12-16 said "unsupported"
  return k ? `<span class="pill ${STATUS_CLASS[k] || ""}" title="${esc(STATUS_TIP[k] || "")}">${esc(k)}</span>` : "—";
}

function matrixTable(dm, labels) {
  return `<h3>Decision matrix</h3><table><tr><th>Option</th>${dm.criteria.map((c) => `<th>${esc(c)}</th>`).join("")}<th>From</th></tr>
    ${dm.options.map((o) => `<tr><td><b>${esc(o.name)}</b><div class="muted small">${esc(o.note || "")}</div></td>
    ${dm.criteria.map((c) => `<td class="c">${esc(o.scores?.[c] ?? "–")}</td>`).join("")}
    <td>${(o.from || []).filter((L) => labels[L]).map((L) => badge(labels[L])).join("")}</td></tr>`).join("")}</table>`;
}

$("#tabs").onclick = (e) => {
  const t = e.target.dataset.tab;
  if (!t) return;
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
  $$(".tab").forEach((d) => d.classList.toggle("hidden", d.id !== `t-${t}`));
};
document.addEventListener("click", (e) => {
  const a = e.target.closest("a.cite");
  if (!a) return;
  e.preventDefault();
  $("#tabs [data-tab=sources]").click();
  document.getElementById(`src-${a.getAttribute("href").split("-")[1]}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
});

$("#followup").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("#fq").value.trim();
  if (!q) return;
  $("#fq").value = ""; $("#fq").placeholder = "Thinking…";
  try { await post(`/api/runs/${runId}/followup`, { q }); } finally { $("#fq").placeholder = "Ask a follow-up…"; }
  renderAnswer(await api(`/api/runs/${runId}`));
};

$("#report").onclick = async () => {
  $("#report").disabled = true; $("#report").textContent = "Writing report…";
  // the POST waits for the whole report, so poll the run meanwhile to show the phase line
  const watch = setInterval(async () => renderPhase(await api(`/api/runs/${runId}`)), 2000);
  try { await post(`/api/runs/${runId}/report`); reportLinks(); }
  catch (err) { $("#report-out").innerHTML = `<p class="error">${esc(err.message)}</p>`; }
  finally {
    clearInterval(watch); renderPhase({});
    $("#report").disabled = false;
    if (!$("#report-out a")) $("#report").textContent = "Sign off & create report";
  }
};
function reportLinks() {
  $("#report-out").innerHTML = `<a class="primary" href="/api/runs/${runId}/report.html" target="_blank">Open report</a>
    <a class="secondary" href="/api/runs/${runId}/report.pdf">Download PDF</a>`;
  $("#report").textContent = "Regenerate report";
}

// ---------- history ----------
async function history() {
  const runs = await api("/api/runs");
  $("#history").innerHTML = runs.map((r) => `<a href="#run/${r.id}" class="${r.id === runId ? "on" : ""}">
    <span>${esc(r.title)}</span><small>${esc(r.status)}</small></a>`).join("");
}
$("#history").onclick = (e) => { const a = e.target.closest("a"); if (a) { e.preventDefault(); openRun(a.getAttribute("href").slice(5)); } };
$$("[data-nav=ask]").forEach((b) => b.onclick = (e) => { e.preventDefault(); clearInterval(poll); runId = null; location.hash = ""; $("#q").value = ""; files = []; renderFiles(); show("ask"); history(); });

init();
