const API_BASE =
  window.location.port === "3000" && ["localhost", "127.0.0.1"].includes(window.location.hostname)
    ? "http://127.0.0.1:8000"
    : window.location.origin;

const state = {
  token: sessionStorage.getItem("rakshika_access_token") || sessionStorage.getItem("uos_access_token"),
  refreshToken: sessionStorage.getItem("rakshika_refresh_token") || sessionStorage.getItem("uos_refresh_token"),
  user: null,
  page: "dashboard",
  projectsCache: [],
};

const $ = (id) => document.getElementById(id);
let refreshPromise = null;
let toastTimer = null;

function node(tag, className = "", text = "") {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== "") el.textContent = String(text);
  return el;
}

function labeledField(labelText, control) {
  const wrap = node("label", "field");
  wrap.append(node("span", "", labelText), control);
  return wrap;
}

function badge(text, variant = "") {
  const el = node("span", `badge ${variant || String(text).toLowerCase().replace(/[^a-z0-9_]/g, "_")}`, String(text).replace(/_/g, " "));
  return el;
}

function empty(msg) {
  return node("div", "empty", msg);
}

function showToast(msg, isError = false) {
  const banner = $("toast-banner");
  if (!banner) return;
  banner.textContent = msg;
  banner.className = isError ? "toast toast-error" : "toast";
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => banner.classList.add("hidden"), 4500);
}

function setContent(title) {
  $("page-title").textContent = title;
  const section = $("page-content");
  section.replaceChildren();
  return section;
}

function saveTokens(access, refresh) {
  state.token = access || null;
  state.refreshToken = refresh || null;
  if (access) {
    sessionStorage.setItem("rakshika_access_token", access);
    sessionStorage.setItem("uos_access_token", access);
  } else {
    sessionStorage.removeItem("rakshika_access_token");
    sessionStorage.removeItem("uos_access_token");
  }
  if (refresh) {
    sessionStorage.setItem("rakshika_refresh_token", refresh);
    sessionStorage.setItem("uos_refresh_token", refresh);
  } else {
    sessionStorage.removeItem("rakshika_refresh_token");
    sessionStorage.removeItem("uos_refresh_token");
  }
}

async function tryRefresh() {
  if (!state.refreshToken) return false;
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: state.refreshToken }),
      });
      if (!res.ok) return false;
      const data = await res.json();
      saveTokens(data.access_token, data.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

async function api(path, options = {}, _retried = false) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    options = { ...options, body: JSON.stringify(options.json) };
    delete options.json;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401 && !_retried && (await tryRefresh())) {
    return api(path, options, true);
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (typeof err.detail === "string") msg = err.detail;
      else if (err.detail?.message) msg = err.detail.message;
      else if (err.error?.message) msg = err.error.message;
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  if (res.status === 204) return null;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res.text();
}

async function downloadFile(path, filename) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
  });
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function refreshProjectsCache() {
  try {
    const data = await api("/api/v1/research/projects?limit=100");
    state.projectsCache = data.items || [];
  } catch {
    state.projectsCache = [];
  }
}

function projectSelect(includeEmpty = true) {
  const sel = node("select");
  if (includeEmpty) {
    const opt = node("option", "", "— Unlinked / Workspace-wide —");
    opt.value = "";
    sel.append(opt);
  }
  for (const p of state.projectsCache) {
    const opt = node("option", "", p.title);
    opt.value = p.id;
    sel.append(opt);
  }
  return sel;
}

function buildChartSvg(title, countsObj) {
  const entries = Object.entries(countsObj || {});
  const width = 460;
  const rowH = 28;
  const height = Math.max(80, 44 + entries.length * rowH);
  const maxVal = Math.max(...entries.map(([, v]) => Number(v) || 0), 1);
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const bars = entries
    .map(([k, v], idx) => {
      const y = 36 + idx * rowH;
      const bw = Math.max(4, Math.round((Number(v) / maxVal) * 230));
      return `<text x="8" y="${y + 13}" font-size="11" fill="#52525b" font-family="Inter,Arial,sans-serif">${esc(k.replace(/_/g, " ").slice(0, 22))}</text>` +
        `<rect x="168" y="${y + 3}" width="230" height="12" rx="3" fill="#e4e4e7"/>` +
        `<rect x="168" y="${y + 3}" width="${bw}" height="12" rx="3" fill="#18181b"/>` +
        `<text x="410" y="${y + 13}" font-size="11" font-weight="600" fill="#18181b" font-family="Inter,Arial,sans-serif">${esc(v)}</text>`;
    })
    .join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">` +
    `<rect width="${width}" height="${height}" fill="#ffffff" rx="6"/>` +
    `<text x="8" y="20" font-size="13" font-weight="600" fill="#09090b" font-family="Inter,Arial,sans-serif">${esc(title)}</text>` +
    bars + `</svg>`;
}

function barChartCard(title, countsObj) {
  const card = node("div", "panel");
  const head = node("div", "section-head");
  head.append(node("h2", "", title));
  const entries = Object.entries(countsObj || {});
  if (entries.length) {
    const dlBtn = node("button", "secondary", "Download SVG");
    dlBtn.type = "button";
    dlBtn.addEventListener("click", () => {
      const svg = buildChartSvg(title, countsObj);
      const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.svg`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    });
    head.append(dlBtn);
  }
  card.append(head);
  if (!entries.length) {
    card.append(empty("No data recorded yet."));
    return card;
  }
  const maxVal = Math.max(...entries.map(([, v]) => Number(v) || 0), 1);
  for (const [label, count] of entries) {
    const row = node("div", "bar-row");
    row.append(node("span", "", label.replace(/_/g, " ")));
    const track = node("div", "bar-track");
    const fill = node("div", "bar-fill");
    fill.style.width = `${Math.max(4, Math.round((Number(count) / maxVal) * 100))}%`;
    track.append(fill);
    row.append(track, node("strong", "", String(count)));
    card.append(row);
  }
  return card;
}

// ---------------------------------------------------------------------------
// 1. Research Dashboard
// ---------------------------------------------------------------------------
async function loadDashboard() {
  const content = setContent("Research Dashboard");

  // Global Source-Grounded RAG Search
  const searchPanel = node("form", "panel");
  searchPanel.append(node("h2", "", "Source-Grounded Research Search (Local RAG)"));
  const searchRow = node("div", "search-bar");
  const searchInput = node("input");
  searchInput.placeholder = "Search across your papers, notes, and manuscripts (zero external calls)…";
  const searchBtn = node("button", "primary", "Search"); searchBtn.type = "submit";
  searchRow.append(searchInput, searchBtn);
  const searchResults = node("div", "list");
  searchResults.style.marginTop = "12px";
  searchPanel.append(searchRow, searchResults);
  searchPanel.addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = searchInput.value.trim();
    if (q.length < 2) { showToast("Enter at least 2 characters to search.", true); return; }
    searchResults.replaceChildren(node("p", "muted", "Searching local embeddings…"));
    try {
      const res = await api(`/api/v1/research/search?q=${encodeURIComponent(q)}&limit=8`);
      searchResults.replaceChildren();
      if (!res.results?.length) {
        searchResults.append(empty("No matching sources, notes, or manuscripts found."));
        return;
      }
      for (const hit of res.results) {
        const card = node("div", "list-card");
        const info = node("div");
        info.append(node("h3", "", hit.title), node("p", "", hit.snippet || ""));
        const meta = node("div", "meta-row");
        meta.append(
          badge(hit.resource_type.replace("research_", "")),
          badge(hit.evidence_status),
          badge(`score ${hit.score}`),
          badge(hit.citation_hint || hit.provenance),
        );
        info.append(meta);
        card.append(info);
        searchResults.append(card);
      }
    } catch (err) {
      searchResults.replaceChildren(node("p", "error", err.message));
    }
  });
  content.append(searchPanel);

  try {
    const data = await api("/api/v1/research/dashboard");
    const c = data.counts || {};
    const metrics = node("div", "grid");
    for (const [label, value] of [
      ["Research Projects", c.projects || 0],
      ["Active Projects", c.active_projects || 0],
      ["Literature Sources", c.sources || 0],
      ["Notes & Evidence", c.notes || 0],
      ["Experiments", c.experiments || 0],
      ["Datasets", c.datasets || 0],
      ["Papers", c.papers || 0],
      ["Library Files", c.documents || 0],
    ]) {
      const m = node("div", "metric");
      m.append(node("span", "", label), node("strong", "", String(value)));
      metrics.append(m);
    }
    content.append(metrics);

    const cols = node("div", "two-col");
    const projPanel = node("div", "panel");
    projPanel.append(node("h2", "", "Recent Research Projects"));
    if (!data.recent_projects?.length) {
      projPanel.append(empty("No research projects yet. Create one in Research Projects."));
    } else {
      const list = node("div", "list");
      for (const p of data.recent_projects) {
        const card = node("div", "list-card");
        const left = node("div");
        left.append(node("h3", "", p.title), node("p", "", p.domain || "General research"));
        card.append(left, badge(p.status));
        list.append(card);
      }
      projPanel.append(list);
    }

    const expPanel = node("div", "panel");
    expPanel.append(node("h2", "", "Recent Experiments"));
    if (!data.recent_experiments?.length) {
      expPanel.append(empty("No experiments logged yet."));
    } else {
      const list = node("div", "list");
      for (const e of data.recent_experiments) {
        const card = node("div", "list-card");
        const left = node("div");
        left.append(node("h3", "", e.title), node("p", "", `Version ${e.version}`));
        card.append(left, badge(e.outcome));
        list.append(card);
      }
      expPanel.append(list);
    }
    cols.append(projPanel, expPanel);
    content.append(cols);

    const srcPanel = node("div", "panel");
    srcPanel.append(node("h2", "", "Recent Literature Sources"));
    if (!data.recent_sources?.length) {
      srcPanel.append(empty("No references added yet. Open Literature Review to add real citations."));
    } else {
      const list = node("div", "list");
      for (const s of data.recent_sources) {
        const card = node("div", "list-card");
        const left = node("div");
        left.append(node("h3", "", s.title), node("p", "", `${s.authors || "Unknown author"}${s.year ? ` (${s.year})` : ""}`));
        card.append(left, badge(s.status));
        list.append(card);
      }
      srcPanel.append(list);
    }
    content.append(srcPanel);
  } catch (err) {
    content.append(node("div", "notice", `Could not load dashboard: ${err.message}`));
  }
}

// ---------------------------------------------------------------------------
// 2. Research Projects
// ---------------------------------------------------------------------------
async function loadProjects() {
  const content = setContent("Research Projects");
  const form = node("form", "panel");
  form.append(node("h2", "", "Create Research Project"));
  const title = node("input"); title.required = true; title.placeholder = "e.g., Prompt Injection Defenses in Local LLMs";
  const domain = node("input"); domain.placeholder = "e.g., AI Security, Cybersecurity";
  const status = node("select");
  for (const s of ["planning", "active", "review", "completed", "archived"]) {
    const opt = node("option", "", s); opt.value = s; status.append(opt);
  }
  const objectives = node("textarea"); objectives.placeholder = "State the core research objectives…";
  const questions = node("textarea"); questions.placeholder = "One research question per line";
  const hypotheses = node("textarea"); hypotheses.placeholder = "One hypothesis per line";
  const methodology = node("textarea"); methodology.placeholder = "Outline study design and evaluation methodology…";
  const submit = node("button", "primary", "Create Project"); submit.type = "submit";
  const row1 = node("div", "form-row");
  row1.append(labeledField("Project title", title), labeledField("Domain / field", domain), labeledField("Status", status));
  const row2 = node("div", "form-row");
  row2.append(labeledField("Research questions (1/line)", questions), labeledField("Hypotheses (1/line)", hypotheses));
  form.append(row1, labeledField("Objectives", objectives), row2, labeledField("Methodology plan", methodology), submit);
  content.append(form);

  const listWrap = node("div", "panel");
  listWrap.append(node("h2", "", "Workspace Projects"));
  const list = node("div", "list");
  listWrap.append(list);
  content.append(listWrap);

  async function render() {
    const data = await api("/api/v1/research/projects?limit=100");
    state.projectsCache = data.items || [];
    list.replaceChildren();
    if (!state.projectsCache.length) {
      list.append(empty("No research projects yet."));
      return;
    }
    for (const p of state.projectsCache) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", p.title), node("p", "", p.objectives || p.methodology_plan || "No objectives recorded."));
      const meta = node("div", "meta-row");
      meta.append(badge(p.status));
      if (p.domain) meta.append(badge(p.domain));
      meta.append(badge(`${(p.research_questions || []).length} RQs`), badge(`${(p.hypotheses || []).length} hypotheses`));
      info.append(meta);
      const del = node("button", "danger", "Delete"); del.type = "button";
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/research/projects/${p.id}`, { method: "DELETE" });
          showToast("Project deleted.");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      const wsBtn = node("button", "secondary", "View Workspace"); wsBtn.type = "button";
      wsBtn.addEventListener("click", async () => {
        try {
          const ws = await api(`/api/v1/research/projects/${p.id}/workspace`);
          const panel = node("div", "panel");
          panel.append(
            node("h2", "", `Linked Lifecycle: ${ws.project.title}`),
            node("p", "muted", `${ws.sources.length} sources · ${ws.notes.length} notes · ${ws.experiments.length} experiments · ${ws.datasets.length} datasets · ${ws.papers.length} papers`),
          );
          const close = node("button", "secondary", "Close"); close.type = "button";
          close.addEventListener("click", () => panel.remove());
          panel.append(close);
          listWrap.prepend(panel);
        } catch (err) { showToast(err.message, true); }
      });
      const act = node("div", "actions"); act.append(wsBtn, del);
      card.append(info, act);
      list.append(card);
    }
  }
  applyFilter.addEventListener("click", () => render().catch((e) => showToast(e.message, true)));
  noteFilter.addEventListener("change", () => render().catch((e) => showToast(e.message, true)));

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/research/projects", {
        method: "POST",
        json: {
          title: title.value,
          domain: domain.value,
          status: status.value,
          objectives: objectives.value,
          research_questions: questions.value.split("\n").map((x) => x.trim()).filter(Boolean),
          hypotheses: hypotheses.value.split("\n").map((x) => x.trim()).filter(Boolean),
          methodology_plan: methodology.value,
        },
      });
      form.reset();
      showToast("Research project created.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 3. Literature Review (+ BibTeX / RIS export)
// ---------------------------------------------------------------------------
async function loadLiterature() {
  const content = setContent("Literature Review");
  await refreshProjectsCache();

  // Auto-import real metadata by DOI (Crossref) or arXiv ID
  const importForm = node("form", "panel");
  importForm.append(node("h2", "", "Auto-Import Reference (DOI / arXiv)"));
  const impProj = projectSelect();
  const impKind = node("select");
  for (const [val, lbl] of [["doi", "DOI (Crossref)"], ["arxiv", "arXiv ID"]]) {
    const o = node("option", "", lbl); o.value = val; impKind.append(o);
  }
  const impId = node("input"); impId.required = true; impId.placeholder = "e.g., 10.1145/... or 2401.12345";
  const impTopic = node("input"); impTopic.placeholder = "Optional topic";
  const impBtn = node("button", "primary", "Fetch & Save Real Metadata"); impBtn.type = "submit";
  const ir = node("div", "form-row");
  ir.append(labeledField("Project", impProj), labeledField("Source", impKind), labeledField("Identifier", impId), labeledField("Topic", impTopic));
  importForm.append(ir, impBtn);
  content.append(importForm);

  const form = node("form", "panel");
  form.append(node("h2", "", "Add Reference / Research Paper"));
  const proj = projectSelect();
  const title = node("input"); title.required = true; title.placeholder = "Exact paper title";
  const authors = node("input"); authors.placeholder = "Author A, Author B";
  const year = node("input"); year.type = "number"; year.min = "1800"; year.max = "2100"; year.placeholder = "2026";
  const venue = node("input"); venue.placeholder = "Journal / conference / arXiv";
  const doi = node("input"); doi.placeholder = "10.xxxx/xxxxx";
  const topic = node("input"); topic.placeholder = "e.g., Prompt Security";
  const status = node("select");
  for (const s of ["to_read", "reading", "reviewed", "cited", "excluded"]) {
    const opt = node("option", "", s); opt.value = s; status.append(opt);
  }
  const sourceType = node("select");
  for (const t of ["paper", "preprint", "book", "dataset", "standard", "web", "report"]) {
    const opt = node("option", "", t); opt.value = t; sourceType.append(opt);
  }
  const notes = node("textarea"); notes.placeholder = "Summary, key claims, or research gaps…";
  const submit = node("button", "primary", "Save Reference"); submit.type = "submit";
  const r1 = node("div", "form-row"); r1.append(labeledField("Project", proj), labeledField("Title", title));
  const r2 = node("div", "form-row"); r2.append(labeledField("Authors", authors), labeledField("Year", year), labeledField("Venue", venue));
  const r3 = node("div", "form-row"); r3.append(labeledField("DOI", doi), labeledField("Topic", topic), labeledField("Type", sourceType), labeledField("Status", status));
  form.append(r1, r2, r3, labeledField("Provenance & notes", notes), submit);
  content.append(form);

  const head = node("div", "section-head");
  head.append(node("h2", "", "References"));
  const actions = node("div", "actions");
  const bibBtn = node("button", "secondary", "Export BibTeX (.bib)");
  bibBtn.addEventListener("click", () => downloadFile("/api/v1/research/sources/export?format=bibtex", "rakshika-references.bib").catch((e) => showToast(e.message, true)));
  const risBtn = node("button", "secondary", "Export RIS (.ris)");
  risBtn.addEventListener("click", () => downloadFile("/api/v1/research/sources/export?format=ris", "rakshika-references.ris").catch((e) => showToast(e.message, true)));
  actions.append(bibBtn, risBtn);
  head.append(actions);

  const panel = node("div", "panel");
  const list = node("div", "list");
  const matrixWrap = node("div", "table-wrap");
  panel.append(head, list, node("h2", "", "Literature Comparison Matrix"), matrixWrap);
  content.append(panel);

  async function render() {
    const data = await api("/api/v1/research/sources?limit=100");
    list.replaceChildren();
    matrixWrap.replaceChildren();
    if (!data.items?.length) {
      list.append(empty("No references saved. Only add verified real sources."));
      matrixWrap.append(empty("Add references above to populate the comparison matrix."));
      return;
    }
    const table = node("table", "matrix-table");
    const thead = node("thead");
    const hr = node("tr");
    for (const h of ["Title", "Authors / Year", "Venue", "Topic", "Type", "Status", "Provenance / DOI"]) {
      hr.append(node("th", "", h));
    }
    thead.append(hr);
    const tbody = node("tbody");
    for (const s of data.items) {
      const tr = node("tr");
      tr.append(
        node("td", "", s.title),
        node("td", "", `${s.authors || "—"}${s.year ? ` (${s.year})` : ""}`),
        node("td", "", s.venue || "—"),
        node("td", "", s.topic || "—"),
        node("td", "", s.source_type),
        node("td", "", s.status),
        node("td", "", s.doi || s.provenance || "—"),
      );
      tbody.append(tr);

      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", s.title), node("p", "", `${s.authors || "Unknown"}${s.year ? ` · ${s.year}` : ""}${s.venue ? ` · ${s.venue}` : ""}`));
      const meta = node("div", "meta-row");
      meta.append(badge(s.status), badge(s.source_type));
      if (s.doi) meta.append(badge(`DOI: ${s.doi}`));
      if (s.topic) meta.append(badge(s.topic));
      info.append(meta);
      const del = node("button", "danger", "Delete"); del.type = "button";
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/research/sources/${s.id}`, { method: "DELETE" });
          showToast("Reference deleted.");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      const stSel = node("select");
      for (const st of ["to_read", "reading", "reviewed", "cited", "excluded"]) {
        const o = node("option", "", st.replace(/_/g, " ")); o.value = st;
        if (st === s.status) o.selected = true;
        stSel.append(o);
      }
      stSel.style.padding = "6px 8px"; stSel.style.fontSize = "12px";
      stSel.addEventListener("change", async () => {
        try {
          await api(`/api/v1/research/sources/${s.id}`, { method: "PATCH", json: { status: stSel.value } });
          showToast(`Status updated to ${stSel.value.replace(/_/g, " ")}.`);
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      const rightActions = node("div", "actions");
      rightActions.append(stSel, del);
      card.append(info, rightActions);
      list.append(card);
    }
    table.append(thead, tbody);
    matrixWrap.append(table);
  }

  importForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    impBtn.disabled = true; impBtn.textContent = "Fetching…";
    try {
      await api("/api/v1/research/sources/import", {
        method: "POST",
        json: { kind: impKind.value, identifier: impId.value, project_id: impProj.value || null, topic: impTopic.value },
      });
      importForm.reset();
      showToast("Verified metadata imported.");
      await render();
    } catch (err) { showToast(err.message, true); }
    finally { impBtn.disabled = false; impBtn.textContent = "Fetch & Save Real Metadata"; }
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/research/sources", {
        method: "POST",
        json: {
          project_id: proj.value || null,
          title: title.value,
          authors: authors.value,
          year: year.value ? Number(year.value) : null,
          venue: venue.value,
          doi: doi.value,
          topic: topic.value,
          source_type: sourceType.value,
          status: status.value,
          abstract_notes: notes.value,
          provenance: "user_entered",
        },
      });
      form.reset();
      showToast("Reference saved.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 4. AI Research Assistant (hardened local-first pipeline)
// ---------------------------------------------------------------------------
async function loadAi() {
  const content = setContent("Raksha — AI Research Assistant");
  content.append(
    node(
      "div",
      "notice",
      "Raksha runs through Rakshika's protected AI pipeline: prompt-injection screening, <untrusted_input> delimiting, human approval gating, and output secret redaction. Raksha never fabricates citations — treat model output as suggestions until verified against real sources."
    )
  );
  // Strict Source-Grounded Q&A (Zero Hallucination — offline/local RAG)
  const qaForm = node("form", "panel");
  qaForm.append(node("h2", "", "Ask Raksha (Strict Source-Grounded Q&A — Zero Fake Citations)"));
  const qaRow = node("div", "search-bar");
  const qaInput = node("input");
  qaInput.required = true;
  qaInput.placeholder = "Ask a question answered ONLY from your saved papers, notes, and drafts…";
  const qaBtn = node("button", "primary", "Find Evidence"); qaBtn.type = "submit";
  qaRow.append(qaInput, qaBtn);
  const qaOut = node("div", "list"); qaOut.style.marginTop = "12px";
  qaForm.append(qaRow, qaOut);
  qaForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    qaOut.replaceChildren(node("p", "muted", "Checking your workspace evidence…"));
    try {
      const res = await api("/api/v1/research/qa", { method: "POST", json: { question: qaInput.value } });
      qaOut.replaceChildren();
      const head = node("div", "meta-row");
      head.append(badge(res.answer_status), node("span", "muted", res.summary));
      qaOut.append(head);
      for (const c of res.citations || []) {
        const card = node("div", "list-card");
        const info = node("div");
        info.append(node("h3", "", c.title), node("p", "", c.snippet || ""));
        const meta = node("div", "meta-row");
        meta.append(badge(c.evidence_status), badge(`score ${c.score}`), badge(c.citation_hint || c.provenance));
        info.append(meta);
        card.append(info);
        qaOut.append(card);
      }
    } catch (err) {
      qaOut.replaceChildren(node("p", "error", err.message));
    }
  });
  content.append(qaForm);

  const provForm = node("form", "panel");
  provForm.append(node("h2", "", "Configure Raksha Provider (Local or Optional Paid Cloud)"));
  const name = node("input"); name.required = true; name.value = "Raksha Local";
  const kind = node("select");
  for (const [val, lbl] of [
    ["disabled", "Disabled (offline)"],
    ["local_ollama", "Local Ollama (Free)"],
    ["aelyrix_local", "Aelyrix Local (Free)"],
    ["openai_compatible_local", "OpenAI-Compatible / Paid BYO Endpoint"],
  ]) {
    const o = node("option", "", lbl); o.value = val; kind.append(o);
  }
  const baseUrl = node("input"); baseUrl.placeholder = "http://127.0.0.1:11434";
  const model = node("input"); model.placeholder = "qwen2.5:7b";
  const r1 = node("div", "form-row"); r1.append(labeledField("Assistant name", name), labeledField("Provider backend", kind));
  const r2 = node("div", "form-row"); r2.append(labeledField("Endpoint URL", baseUrl), labeledField("Model name", model));
  const saveProv = node("button", "primary", "Save Raksha Provider"); saveProv.type = "submit";
  provForm.append(r1, r2, saveProv);

  const runForm = node("form", "panel");
  runForm.append(node("h2", "", "Ask Raksha"));
  const providerSel = node("select"); providerSel.required = true;
  const taskType = node("select");
  for (const t of ["summarize", "classify", "qa_review", "draft_work_item"]) {
    const o = node("option", "", t); o.value = t; taskType.append(o);
  }
  const prompt = node("textarea"); prompt.required = true; prompt.placeholder = "Ask Raksha to analyze a research question, critique a hypothesis, or summarize your notes…";
  const templates = node("div", "cite-chips");
  for (const [label, text] of [
    ["RQ Analysis", "Analyze the clarity, scope, and measurability of this research question: "],
    ["Gap Summary", "Identify potential research gaps and missing baselines from these notes: "],
    ["Reviewer #2 Critique", "Act as a strict peer reviewer. List threats to validity and weak assumptions in: "],
    ["Methodology Check", "Review this methodology for reproducibility (seeds, environment, metrics, limitations): "],
    ["Abstract Outline", "Suggest an IMRaD abstract outline distinguishing verified results from hypotheses for: "],
  ]) {
    const chip = node("button", "secondary", label);
    chip.type = "button";
    chip.style.fontSize = "11.5px";
    chip.style.padding = "4px 9px";
    chip.addEventListener("click", () => {
      prompt.value = text;
      prompt.focus();
    });
    templates.append(chip);
  }
  const submitRun = node("button", "primary", "Submit to Raksha"); submitRun.type = "submit";
  const rr = node("div", "form-row"); rr.append(labeledField("Provider", providerSel), labeledField("Task type", taskType));
  runForm.append(rr, templates, labeledField("Research prompt (screened for prompt injection)", prompt), submitRun);

  const runsPanel = node("div", "panel");
  runsPanel.append(node("h2", "", "Recent Raksha Runs"));
  const runsList = node("div", "list");
  runsPanel.append(runsList);

  content.append(provForm, runForm, runsPanel);

  async function render() {
    const provs = await api("/api/v1/ai/providers").catch(() => ({ items: [] }));
    providerSel.replaceChildren();
    for (const p of provs.items || []) {
      const o = node("option", "", `${p.name} (${p.provider_kind})`);
      o.value = p.id;
      providerSel.append(o);
    }
    const runs = await api("/api/v1/ai/runs?limit=30").catch(() => ({ items: [] }));
    runsList.replaceChildren();
    if (!runs.items?.length) {
      runsList.append(empty("No AI research runs submitted yet."));
      return;
    }
    for (const r of runs.items) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", `${r.task_type}`), node("p", "", r.prompt_summary));
      if (r.error) info.append(node("p", "error", r.error));
      const meta = node("div", "meta-row");
      meta.append(badge(r.status));
      info.append(meta);
      card.append(info);
      runsList.append(card);
    }
  }

  provForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/ai/providers", {
        method: "POST",
        json: { name: name.value, provider_kind: kind.value, base_url: baseUrl.value, model_name: model.value, require_human_approval: true },
      });
      provForm.reset();
      showToast("AI provider registered.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });

  runForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/ai/runs", {
        method: "POST",
        json: { provider_id: providerSel.value, task_type: taskType.value, prompt_summary: prompt.value },
      });
      prompt.value = "";
      showToast("AI task submitted (awaiting human approval if required).");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 5. Research Notes & Evidence
// ---------------------------------------------------------------------------
async function loadNotes() {
  const content = setContent("Research Notes");
  await refreshProjectsCache();
  const form = node("form", "panel");
  form.append(node("h2", "", "Create Research Note / Evidence Item"));
  const proj = projectSelect();
  const title = node("input"); title.required = true; title.placeholder = "Observation or claim title";
  const category = node("input"); category.value = "observation";
  const evStatus = node("select");
  for (const s of ["verified_fact", "source_derived", "hypothesis", "suggestion", "unknown"]) {
    const o = node("option", "", s.replace(/_/g, " ")); o.value = s; evStatus.append(o);
  }
  const tags = node("input"); tags.placeholder = "comma, separated, tags";
  const body = node("textarea"); body.placeholder = "Structured evidence, quote, or decision rationale…";
  const submit = node("button", "primary", "Save Note"); submit.type = "submit";
  const r1 = node("div", "form-row"); r1.append(labeledField("Project", proj), labeledField("Title", title));
  const r2 = node("div", "form-row"); r2.append(labeledField("Category", category), labeledField("Epistemic status", evStatus), labeledField("Tags", tags));
  form.append(r1, r2, labeledField("Note content", body), submit);
  content.append(form);

  const panel = node("div", "panel");
  panel.append(node("h2", "", "Knowledge Base"));
  const filterRow = node("div", "search-bar");
  filterRow.style.marginBottom = "12px";
  const noteSearch = node("input"); noteSearch.placeholder = "Filter notes by keyword…";
  const noteFilter = node("select");
  for (const [val, lbl] of [
    ["", "All epistemic statuses"],
    ["verified_fact", "Verified fact"],
    ["source_derived", "Source derived"],
    ["hypothesis", "Hypothesis"],
    ["suggestion", "Suggestion"],
    ["unknown", "Unknown"],
  ]) {
    const o = node("option", "", lbl); o.value = val; noteFilter.append(o);
  }
  const applyFilter = node("button", "secondary", "Filter"); applyFilter.type = "button";
  filterRow.append(noteSearch, noteFilter, applyFilter);
  const list = node("div", "list");
  panel.append(filterRow, list);
  content.append(panel);

  async function render() {
    const params = new URLSearchParams({ limit: "100" });
    if (noteSearch.value.trim()) params.set("q", noteSearch.value.trim());
    if (noteFilter.value) params.set("evidence_status", noteFilter.value);
    const data = await api(`/api/v1/research/notes?${params.toString()}`);
    list.replaceChildren();
    if (!data.items?.length) {
      list.append(empty("No research notes recorded yet."));
      return;
    }
    for (const n of data.items) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", n.title), node("p", "", n.body || "No details."));
      const meta = node("div", "meta-row");
      meta.append(badge(n.evidence_status), badge(n.category), badge(`v${n.version}`));
      for (const t of n.tags || []) meta.append(badge(`#${t}`));
      info.append(meta);
      const del = node("button", "danger", "Delete"); del.type = "button";
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/research/notes/${n.id}`, { method: "DELETE" });
          showToast("Note deleted.");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      card.append(info, del);
      list.append(card);
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/research/notes", {
        method: "POST",
        json: {
          project_id: proj.value || null,
          title: title.value,
          category: category.value,
          evidence_status: evStatus.value,
          tags: tags.value.split(",").map((x) => x.trim()).filter(Boolean),
          body: body.value,
        },
      });
      form.reset();
      showToast("Note saved.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 6. Experiments & Reproducibility
// ---------------------------------------------------------------------------
async function loadExperiments() {
  const content = setContent("Experiments");
  await refreshProjectsCache();
  const form = node("form", "panel");
  form.append(node("h2", "", "Log Experiment Run"));
  const proj = projectSelect();
  const title = node("input"); title.required = true; title.placeholder = "Experiment title";
  const env = node("input"); env.placeholder = "Isolated local testbed / Python 3.13";
  const outcome = node("select");
  for (const o of ["planned", "running", "pass", "fail", "inconclusive"]) {
    const opt = node("option", "", o); opt.value = o; outcome.append(opt);
  }
  const methodology = node("textarea"); methodology.placeholder = "Steps, controls, parameters…";
  const limitations = node("textarea"); limitations.placeholder = "Known limitations and threats to validity…";
  const submit = node("button", "primary", "Record Experiment"); submit.type = "submit";
  const r1 = node("div", "form-row"); r1.append(labeledField("Project", proj), labeledField("Title", title));
  const r2 = node("div", "form-row"); r2.append(labeledField("Authorized environment", env), labeledField("Outcome", outcome));
  form.append(r1, r2, labeledField("Methodology", methodology), labeledField("Limitations", limitations), submit);
  content.append(form);

  const panel = node("div", "panel");
  panel.append(node("h2", "", "Experiment Registry"));
  const list = node("div", "list");
  panel.append(list);

  // Side-by-side Experiment Compare panel
  const cmpPanel = node("form", "panel");
  cmpPanel.append(node("h2", "", "Compare Two Experiments"));
  const selA = node("select"); const selB = node("select");
  const cmpBtn = node("button", "secondary", "Compare Selected"); cmpBtn.type = "submit";
  const cmpRow = node("div", "form-row");
  cmpRow.append(labeledField("Baseline", selA), labeledField("Candidate", selB));
  const cmpOut = node("div", "");
  cmpPanel.append(cmpRow, cmpBtn, cmpOut);
  content.append(panel, cmpPanel);

  cmpPanel.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!selA.value || !selB.value || selA.value === selB.value) {
      showToast("Select two different experiments to compare.", true);
      return;
    }
    try {
      const cmp = await api(`/api/v1/research/experiments/compare?ids=${encodeURIComponent(selA.value)},${encodeURIComponent(selB.value)}`);
      const wrap = node("div", "table-wrap");
      const tbl = node("table", "matrix-table");
      const th = node("tr");
      th.append(node("th", "", "Metric / Field"), node("th", "", cmp.baseline.title), node("th", "", cmp.candidate.title), node("th", "", "Delta"));
      const thead = node("thead"); thead.append(th);
      const tbody = node("tbody");
      const trOut = node("tr");
      trOut.append(node("td", "", "Outcome"), node("td", "", cmp.baseline.outcome), node("td", "", cmp.candidate.outcome), node("td", "", "—"));
      tbody.append(trOut);
      for (const [k, v] of Object.entries(cmp.metric_deltas || {})) {
        const tr = node("tr");
        tr.append(node("td", "", k), node("td", "", String(v.baseline ?? "—")), node("td", "", String(v.candidate ?? "—")), node("td", "", v.delta === null ? "—" : String(v.delta)));
        tbody.append(tr);
      }
      tbl.append(thead, tbody);
      wrap.append(tbl);
      cmpOut.replaceChildren(wrap);
    } catch (err) { showToast(err.message, true); }
  });

  async function render() {
    const data = await api("/api/v1/research/experiments?limit=100");
    list.replaceChildren();
    selA.replaceChildren(); selB.replaceChildren();
    for (const ex of data.items || []) {
      const o1 = node("option", "", `${ex.title} (${ex.outcome})`); o1.value = ex.id; selA.append(o1);
      const o2 = node("option", "", `${ex.title} (${ex.outcome})`); o2.value = ex.id; selB.append(o2);
    }
    if ((data.items || []).length > 1) selB.selectedIndex = 1;
    if (!data.items?.length) {
      list.append(empty("No experiments logged yet."));
      return;
    }
    for (const ex of data.items) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", ex.title), node("p", "", ex.methodology || ex.limitations || "No details."));
      const meta = node("div", "meta-row");
      meta.append(badge(ex.outcome), badge(`v${ex.version}`));
      if (ex.reproducibility_hash) meta.append(badge(`SHA256: ${ex.reproducibility_hash.slice(0, 12)}…`));
      info.append(meta);
      const del = node("button", "danger", "Delete"); del.type = "button";
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/research/experiments/${ex.id}`, { method: "DELETE" });
          showToast("Experiment deleted.");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      card.append(info, del);
      list.append(card);
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/research/experiments", {
        method: "POST",
        json: {
          project_id: proj.value || null,
          title: title.value,
          environment: env.value,
          outcome: outcome.value,
          methodology: methodology.value,
          limitations: limitations.value,
          authorized_env: true,
        },
      });
      form.reset();
      showToast("Experiment recorded with reproducibility SHA-256 hash.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 7. Research Data
// ---------------------------------------------------------------------------
async function loadDatasets() {
  const content = setContent("Research Data");
  await refreshProjectsCache();
  const form = node("form", "panel");
  form.append(node("h2", "", "Register Dataset"));
  const proj = projectSelect();
  const name = node("input"); name.required = true; name.placeholder = "Dataset name";
  const version = node("input"); version.value = "1.0.0";
  const cls = node("select");
  for (const c of ["public", "internal", "confidential"]) {
    const o = node("option", "", c); o.value = c; cls.append(o);
  }
  const checksum = node("input"); checksum.placeholder = "Optional SHA-256 integrity hash";
  const desc = node("textarea"); desc.placeholder = "Provenance, schema, licensing, and handling rules…";
  const submit = node("button", "primary", "Register Dataset"); submit.type = "submit";
  const r1 = node("div", "form-row"); r1.append(labeledField("Project", proj), labeledField("Dataset name", name));
  const r2 = node("div", "form-row"); r2.append(labeledField("Version", version), labeledField("Classification", cls), labeledField("SHA-256 checksum", checksum));
  form.append(r1, r2, labeledField("Description & schema", desc), submit);
  content.append(form);

  const panel = node("div", "panel");
  panel.append(node("h2", "", "Registered Datasets"));
  const list = node("div", "list");
  panel.append(list);
  content.append(panel);

  async function render() {
    const data = await api("/api/v1/research/datasets?limit=100");
    list.replaceChildren();
    if (!data.items?.length) {
      list.append(empty("No datasets registered yet."));
      return;
    }
    for (const d of data.items) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", d.name), node("p", "", d.description || "No description."));
      const meta = node("div", "meta-row");
      meta.append(badge(d.classification), badge(`v${d.version}`));
      if (d.sha256_checksum) meta.append(badge(`SHA256: ${d.sha256_checksum.slice(0, 12)}…`));
      info.append(meta);
      const del = node("button", "danger", "Delete"); del.type = "button";
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/research/datasets/${d.id}`, { method: "DELETE" });
          showToast("Dataset removed.");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      card.append(info, del);
      list.append(card);
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/research/datasets", {
        method: "POST",
        json: {
          project_id: proj.value || null,
          name: name.value,
          version: version.value,
          classification: cls.value,
          sha256_checksum: checksum.value,
          description: desc.value,
        },
      });
      form.reset();
      showToast("Dataset registered.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 8. Analysis & Visualization
// ---------------------------------------------------------------------------
async function loadAnalysis() {
  const content = setContent("Analysis & Visualization");
  const data = await api("/api/v1/research/analysis");
  content.append(node("div", "notice", data.reproducibility_note));
  const cols = node("div", "two-col");
  cols.append(
    barChartCard("Projects by Status", data.project_status),
    barChartCard("Experiment Outcomes", data.experiment_outcomes),
    barChartCard("Literature by Review Status", data.source_status),
    barChartCard("Notes by Epistemic Status", data.note_evidence),
    barChartCard("Top Literature Topics", data.source_topics),
    barChartCard("Dataset Classification", data.dataset_classification),
  );
  content.append(cols);

  // Interactive Citation & Topic Knowledge Graph (SVG)
  const graphPanel = node("div", "panel");
  graphPanel.append(node("h2", "", "Citation & Topic Knowledge Graph"));
  const gdata = await api("/api/v1/research/graph").catch(() => ({ nodes: [], edges: [] }));
  if (!gdata.nodes?.length) {
    graphPanel.append(empty("Add projects, references, notes, and papers to visualize connections."));
  } else {
    const w = 720, h = 280, cx = w / 2, cy = h / 2, r = 105;
    const pos = {};
    const nlist = gdata.nodes.slice(0, 24);
    nlist.forEach((n, i) => {
      const a = (2 * Math.PI * i) / Math.max(nlist.length, 1);
      pos[n.id] = [Math.round(cx + r * 1.9 * Math.cos(a)), Math.round(cy + r * Math.sin(a))];
    });
    const colors = { project: "#18181b", source: "#1d4ed8", topic: "#0f766e", note: "#854d0e", paper: "#6d28d9" };
    const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    const edgeLines = (gdata.edges || [])
      .filter((e) => pos[e.from] && pos[e.to])
      .map((e) => `<line x1="${pos[e.from][0]}" y1="${pos[e.from][1]}" x2="${pos[e.to][0]}" y2="${pos[e.to][1]}" stroke="#c9c9c2" stroke-width="1.2"/>`)
      .join("");
    const nodeDots = nlist
      .map((n) => {
        const [x, y] = pos[n.id];
        return `<circle cx="${x}" cy="${y}" r="8" fill="${colors[n.kind] || "#52525b"}"/>` +
          `<text x="${x + 12}" y="${y + 4}" font-size="11" fill="#3f3f46" font-family="Inter,Arial,sans-serif">${esc(n.label.slice(0, 24))}</text>`;
      })
      .join("");
    const svgStr = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" class="chart-svg"><rect width="${w}" height="${h}" fill="#fafaf9" rx="8"/>${edgeLines}${nodeDots}</svg>`;
    const wrap = node("div");
    wrap.innerHTML = svgStr;
    const dl = node("button", "secondary", "Download Graph SVG"); dl.type = "button"; dl.style.marginTop = "10px";
    dl.addEventListener("click", () => {
      const blob = new Blob([svgStr], { type: "image/svg+xml;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a"); a.href = url; a.download = "rakshika-knowledge-graph.svg";
      document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    });
    graphPanel.append(wrap, dl, node("p", "muted", `${gdata.nodes.length} nodes · ${gdata.edges.length} edges`));
  }
  content.append(graphPanel);
}

// ---------------------------------------------------------------------------
// 9. Research Papers (+ Markdown / LaTeX Overleaf Export)
// ---------------------------------------------------------------------------
async function loadPapers() {
  const content = setContent("Research Papers");
  await refreshProjectsCache();
  const form = node("form", "panel");
  form.append(node("h2", "", "Create Research Paper Draft"));
  const proj = projectSelect();
  const title = node("input"); title.required = true; title.placeholder = "Manuscript title";
  const authors = node("input"); authors.placeholder = "Author names";
  const abstract = node("textarea"); abstract.placeholder = "Abstract…";
  const intro = node("textarea"); intro.placeholder = "Introduction…";
  const method = node("textarea"); method.placeholder = "Methodology…";
  const results = node("textarea"); results.placeholder = "Results…";
  const conclusion = node("textarea"); conclusion.placeholder = "Conclusion & future work…";
  const submit = node("button", "primary", "Save Manuscript"); submit.type = "submit";
  const r1 = node("div", "form-row"); r1.append(labeledField("Project", proj), labeledField("Title", title), labeledField("Authors", authors));
  form.append(r1, labeledField("Abstract", abstract), labeledField("Introduction", intro), labeledField("Methodology", method), labeledField("Results", results), labeledField("Conclusion", conclusion), submit);
  content.append(form);

  const panel = node("div", "panel");
  panel.append(node("h2", "", "Manuscripts (Markdown, LaTeX & Overleaf ZIP Export)"));
  const list = node("div", "list");
  panel.append(list);
  const detailPanel = node("div", "panel hidden");
  content.append(panel, detailPanel);

  async function openPaperTools(paper) {
    detailPanel.classList.remove("hidden");
    detailPanel.replaceChildren(node("h2", "", `Review & Reproducibility: ${paper.title}`));

    // Reproducibility Checklist
    const chk = await api(`/api/v1/research/papers/${paper.id}/checklist`);
    const chkBox = node("div", "panel");
    chkBox.append(node("h2", "", `Reproducibility Checklist (${chk.passed}/${chk.total})`));
    for (const item of chk.items || []) {
      const row = node("div", "check-item");
      row.append(node("span", "", item.label), badge(item.passed ? "pass" : "missing", item.passed ? "pass" : "fail"));
      chkBox.append(row);
    }
    chkBox.append(node("p", "muted", chk.note));

    // Inline Comments & Review Threads
    const cmtBox = node("div", "panel");
    cmtBox.append(node("h2", "", "Inline Review Comments"));
    const cmtForm = node("form");
    const sectionSel = node("select");
    for (const s of ["general", "abstract", "introduction", "related_work", "methodology", "results", "discussion", "limitations", "conclusion"]) {
      const o = node("option", "", s.replace(/_/g, " ")); o.value = s; sectionSel.append(o);
    }
    const anchor = node("input"); anchor.placeholder = "Optional quoted text anchor…";
    const cmtBody = node("textarea"); cmtBody.required = true; cmtBody.placeholder = "Add review feedback, missing baseline note, or question…";
    const cmtSubmit = node("button", "primary", "Post Comment"); cmtSubmit.type = "submit";
    const cr = node("div", "form-row"); cr.append(labeledField("Section", sectionSel), labeledField("Anchor quote", anchor));
    cmtForm.append(cr, labeledField("Comment", cmtBody), cmtSubmit);
    const cmtList = node("div", "list");
    cmtList.style.marginTop = "12px";
    cmtBox.append(cmtForm, cmtList);

    async function renderComments() {
      const data = await api(`/api/v1/research/papers/${paper.id}/comments`);
      cmtList.replaceChildren();
      if (!data.items?.length) {
        cmtList.append(empty("No review comments yet."));
        return;
      }
      for (const c of data.items) {
        const card = node("div", `comment-card ${c.status}`);
        const head = node("div", "meta-row");
        head.append(badge(c.section), badge(c.status));
        card.append(head);
        if (c.anchor_text) card.append(node("p", "anchor-quote", `"${c.anchor_text}"`));
        card.append(node("p", "", c.body));
        const toggleBtn = node("button", "secondary", c.status === "open" ? "Mark Resolved" : "Reopen");
        toggleBtn.style.marginTop = "8px";
        toggleBtn.addEventListener("click", async () => {
          await api(`/api/v1/research/papers/${paper.id}/comments/${c.id}`, {
            method: "PATCH",
            json: { status: c.status === "open" ? "resolved" : "open" },
          });
          await renderComments();
        });
        card.append(toggleBtn);
        cmtList.append(card);
      }
    }

    cmtForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api(`/api/v1/research/papers/${paper.id}/comments`, {
          method: "POST",
          json: { section: sectionSel.value, anchor_text: anchor.value, body: cmtBody.value },
        });
        cmtForm.reset();
        showToast("Comment posted.");
        await renderComments();
      } catch (err) { showToast(err.message, true); }
    });

    detailPanel.append(chkBox);

    // Split-Pane Live Manuscript Editor with \cite{} quick insert
    const editorBox = node("div", "panel");
    editorBox.append(node("h2", "", "Split-Pane Editor & Live Preview"));
    const split = node("div", "split-editor");
    const leftPane = node("div");
    const editSec = node("select");
    for (const s of ["abstract", "introduction", "related_work", "methodology", "results", "discussion", "limitations", "conclusion"]) {
      const o = node("option", "", s.replace(/_/g, " ")); o.value = s; editSec.append(o);
    }
    const editArea = node("textarea");
    editArea.style.minHeight = "220px";
    editArea.value = paper[editSec.value] || "";
    const draftMap = { ...paper };
    const rightPane = node("div", "preview-pane");

    function updatePreview() {
      rightPane.replaceChildren(node("h4", "", draftMap.title || "Untitled"));
      for (const s of ["abstract", "introduction", "related_work", "methodology", "results", "discussion", "limitations", "conclusion"]) {
        if (draftMap[s] && draftMap[s].trim()) {
          rightPane.append(node("h4", "", s.replace(/_/g, " ")), node("p", "", draftMap[s]));
        }
      }
    }
    editSec.addEventListener("change", () => { editArea.value = draftMap[editSec.value] || ""; });
    editArea.addEventListener("input", () => { draftMap[editSec.value] = editArea.value; updatePreview(); });

    // Citation quick-insert chips from real stored references
    const chips = node("div", "cite-chips");
    const refsData = await api("/api/v1/research/sources?limit=25").catch(() => ({ items: [] }));
    for (const ref of (refsData.items || []).slice(0, 8)) {
      const key = `${(ref.authors || "ref").split(",")[0].split(" ").pop().toLowerCase().replace(/[^a-z0-9]/g, "") || "ref"}${ref.year || "nd"}${ref.id.replace(/-/g, "").slice(0, 6)}`;
      const chip = node("button", "secondary", `\\cite{${key}}`);
      chip.type = "button";
      chip.title = ref.title;
      chip.style.fontSize = "11px";
      chip.style.padding = "3px 8px";
      chip.addEventListener("click", () => {
        const pos = editArea.selectionStart ?? editArea.value.length;
        const insert = ` \\cite{${key}}`;
        editArea.value = editArea.value.slice(0, pos) + insert + editArea.value.slice(pos);
        draftMap[editSec.value] = editArea.value;
        updatePreview();
      });
      chips.append(chip);
    }

    const saveEditBtn = node("button", "primary", "Save Changes (Bump Version)");
    saveEditBtn.type = "button";
    saveEditBtn.addEventListener("click", async () => {
      try {
        const payload = {};
        for (const s of ["abstract", "introduction", "related_work", "methodology", "results", "discussion", "limitations", "conclusion"]) {
          payload[s] = draftMap[s] || "";
        }
        const updated = await api(`/api/v1/research/papers/${paper.id}`, { method: "PATCH", json: payload });
        Object.assign(paper, updated);
        showToast(`Saved manuscript v${updated.version}.`);
      } catch (err) { showToast(err.message, true); }
    });

    leftPane.append(labeledField("Section", editSec), labeledField("Content", editArea), chips, saveEditBtn);
    split.append(leftPane, rightPane);
    editorBox.append(split);
    updatePreview();

    detailPanel.append(editorBox, cmtBox);
    await renderComments();
    detailPanel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function render() {
    const data = await api("/api/v1/research/papers?limit=100");
    list.replaceChildren();
    if (!data.items?.length) {
      list.append(empty("No manuscripts yet."));
      return;
    }
    for (const p of data.items) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", p.title), node("p", "", p.authors || "Authors unspecified"));
      const meta = node("div", "meta-row");
      meta.append(badge(p.status), badge(`v${p.version}`));
      info.append(meta);
      const actions = node("div", "actions");
      const reviewBtn = node("button", "primary", "Review & Checklist");
      reviewBtn.addEventListener("click", () => openPaperTools(p).catch((e) => showToast(e.message, true)));
      const shareBtn = node("button", "secondary", "Share Link (7d)");
      shareBtn.addEventListener("click", async () => {
        try {
          const s = await api(`/api/v1/research/papers/${p.id}/share-link?expires_hours=168`, { method: "POST" });
          const fullUrl = `${API_BASE}${s.share_path}`;
          if (navigator.clipboard) await navigator.clipboard.writeText(fullUrl).catch(() => {});
          showToast(`Read-only link created (copied): ${fullUrl}`);
        } catch (err) { showToast(err.message, true); }
      });
      const zipBtn = node("button", "secondary", "Overleaf (.zip)");
      zipBtn.addEventListener("click", () => downloadFile(`/api/v1/research/papers/${p.id}/export?format=overleaf_zip`, `rakshika-overleaf-${p.id}.zip`).catch((e) => showToast(e.message, true)));
      const md = node("button", "secondary", "Markdown (.md)");
      md.addEventListener("click", () => downloadFile(`/api/v1/research/papers/${p.id}/export?format=markdown`, `${p.id}.md`).catch((e) => showToast(e.message, true)));
      const tex = node("button", "secondary", "LaTeX (.tex)");
      tex.addEventListener("click", () => downloadFile(`/api/v1/research/papers/${p.id}/export?format=latex`, `${p.id}.tex`).catch((e) => showToast(e.message, true)));
      const del = node("button", "danger", "Delete");
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/research/papers/${p.id}`, { method: "DELETE" });
          showToast("Manuscript deleted.");
          detailPanel.classList.add("hidden");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      actions.append(reviewBtn, shareBtn, zipBtn, md, tex, del);
      card.append(info, actions);
      list.append(card);
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/v1/research/papers", {
        method: "POST",
        json: {
          project_id: proj.value || null,
          title: title.value,
          authors: authors.value,
          abstract: abstract.value,
          introduction: intro.value,
          methodology: method.value,
          results: results.value,
          conclusion: conclusion.value,
        },
      });
      form.reset();
      showToast("Manuscript saved.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 10. Research Library (Encrypted document vault)
// ---------------------------------------------------------------------------
async function loadLibrary() {
  const content = setContent("Research Library");
  const uploadForm = node("form", "panel");
  uploadForm.append(node("h2", "", "Upload Encrypted Research Document"));
  const title = node("input"); title.required = true; title.placeholder = "Document title";
  const desc = node("input"); desc.placeholder = "Short description";
  const file = node("input"); file.type = "file"; file.required = true;
  const submit = node("button", "primary", "Upload (AES-256-GCM Encrypted)"); submit.type = "submit";
  const r = node("div", "form-row"); r.append(labeledField("Title", title), labeledField("Description", desc), labeledField("File (PDF/PNG/JPEG/TXT/CSV/JSON)", file));
  uploadForm.append(r, submit);
  content.append(uploadForm);

  const panel = node("div", "panel");
  panel.append(node("h2", "", "Stored Library Documents"));
  const list = node("div", "list");
  panel.append(list);
  content.append(panel);

  async function render() {
    const data = await api("/api/v1/shared/documents?limit=100");
    list.replaceChildren();
    if (!data.items?.length) {
      list.append(empty("No documents uploaded yet."));
      return;
    }
    for (const d of data.items) {
      const card = node("div", "list-card");
      const info = node("div");
      info.append(node("h3", "", d.title), node("p", "", `${d.content_type} · ${d.size_bytes} bytes`));
      const actions = node("div", "actions");
      const dl = node("button", "secondary", "Download");
      dl.addEventListener("click", () => downloadFile(`/api/v1/shared/documents/${d.id}/download`, d.title).catch((e) => showToast(e.message, true)));
      const extBtn = node("button", "secondary", "Extract → Note");
      extBtn.addEventListener("click", async () => {
        try {
          const ext = await api(`/api/v1/shared/documents/${d.id}/extract-text`);
          if (!ext.text) {
            showToast("No extractable text found in this file (e.g., scanned PDF or image).", true);
            return;
          }
          await api("/api/v1/research/notes", {
            method: "POST",
            json: {
              title: `Extract: ${d.title}`,
              body: ext.text.slice(0, 10000),
              category: "extract",
              evidence_status: "source_derived",
              tags: ["library-extract"],
            },
          });
          showToast("Extracted text saved to Research Notes.");
        } catch (err) { showToast(err.message, true); }
      });
      const del = node("button", "danger", "Delete");
      del.addEventListener("click", async () => {
        try {
          await api(`/api/v1/shared/documents/${d.id}`, { method: "DELETE" });
          showToast("Document deleted.");
          await render();
        } catch (err) { showToast(err.message, true); }
      });
      actions.append(dl, extBtn, del);
      card.append(info, actions);
      list.append(card);
    }
  }

  uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!file.files?.[0]) return;
    const fd = new FormData();
    fd.append("title", title.value);
    fd.append("description", desc.value);
    fd.append("file", file.files[0]);
    try {
      await api("/api/v1/shared/documents/upload", { method: "POST", body: fd });
      uploadForm.reset();
      showToast("Document encrypted and stored.");
      await render();
    } catch (err) { showToast(err.message, true); }
  });
  await render();
}

// ---------------------------------------------------------------------------
// 11. Research Settings (Profile, MFA, Sessions, Security Audit)
// ---------------------------------------------------------------------------
async function loadSettings() {
  const content = setContent("Research Settings");
  const profile = node("div", "panel");
  profile.append(node("h2", "", "Researcher Profile"));
  profile.append(node("p", "", `Name: ${state.user?.display_name || "—"}`));
  profile.append(node("p", "muted", `Email: ${state.user?.email || "—"} · Roles: ${(state.user?.roles || []).join(", ") || "—"}`));
  content.append(profile);

  const mfaPanel = node("div", "panel");
  mfaPanel.append(node("h2", "", "Multi-Factor Authentication (TOTP)"));
  const mfaStatus = await api("/api/v1/auth/mfa").catch(() => ({ enabled: false }));
  mfaPanel.append(node("p", "", mfaStatus.enabled ? "MFA is enabled on this account." : "MFA is currently disabled."));
  if (!mfaStatus.enabled) {
    const btn = node("button", "primary", "Start MFA Enrollment");
    const secretBox = node("div", "");
    btn.addEventListener("click", async () => {
      try {
        const res = await api("/api/v1/auth/mfa/enroll", { method: "POST" });
        secretBox.replaceChildren(
          node("div", "code", `Secret: ${res.secret}\nURI: ${res.otpauth_uri}\nRecovery codes:\n${(res.recovery_codes || []).join("\n")}`)
        );
        showToast("MFA enrollment started. Verify a 6-digit code via API or next login.");
      } catch (err) { showToast(err.message, true); }
    });
    mfaPanel.append(btn, secretBox);
  }
  content.append(mfaPanel);

  const sessPanel = node("div", "panel");
  sessPanel.append(node("h2", "", "Active Sessions"));
  const sessData = await api("/api/v1/auth/sessions").catch(() => ({ items: [] }));
  const sessList = node("div", "list");
  for (const s of sessData.items || []) {
    const card = node("div", "list-card");
    card.append(node("p", "code", `${s.id} · expires ${s.expires_at}`));
    const rev = node("button", "secondary", "Revoke");
    rev.addEventListener("click", async () => {
      try {
        await api(`/api/v1/auth/sessions/${s.id}`, { method: "DELETE" });
        showToast("Session revoked.");
        loadSettings();
      } catch (err) { showToast(err.message, true); }
    });
    card.append(rev);
    sessList.append(card);
  }
  if (!sessData.items?.length) sessList.append(empty("No active sessions found."));
  sessPanel.append(sessList);
  content.append(sessPanel);

  // Free / Local vs Optional Paid / Cloud Provider Options
  const optPanel = node("div", "panel");
  optPanel.append(node("h2", "", "Hosting & Provider Options (Free Local or Optional Paid)"));
  optPanel.append(node("p", "muted", "Choose self-hosted free defaults or bring your own paid/cloud server and API credentials via server environment variables."));
  const optData = await api("/api/v1/research/deployment-options").catch(() => ({ options: [] }));
  const wrap = node("div", "table-wrap");
  const tbl = node("table", "matrix-table");
  const hr = node("tr");
  for (const h of ["Component", "Free / Local", "Optional Paid / Cloud", "Active", "Status"]) hr.append(node("th", "", h));
  const thead = node("thead"); thead.append(hr);
  const tbody = node("tbody");
  for (const opt of optData.options || []) {
    const tr = node("tr");
    tr.append(
      node("td", "", opt.component),
      node("td", "", opt.free_option),
      node("td", "", opt.optional_paid),
      node("td", "", opt.active),
      node("td", "", opt.configured ? "Ready" : "Not configured"),
    );
    tbody.append(tr);
  }
  tbl.append(thead, tbody);
  wrap.append(tbl);
  optPanel.append(wrap);
  content.append(optPanel);

  // Zero Vendor Lock-In: Full Workspace Export
  const expPanel = node("div", "panel");
  expPanel.append(
    node("h2", "", "Data Ownership & Full Export (Zero Vendor Lock-In)"),
    node("p", "muted", "Download all of your projects, references, notes, experiments, datasets, manuscripts, and review comments as a portable JSON archive."),
  );
  const expBtn = node("button", "secondary", "Download Full Workspace Export (.json)");
  expBtn.addEventListener("click", () =>
    downloadFile("/api/v1/research/export-all", "rakshika-workspace-export.json").catch((e) => showToast(e.message, true)),
  );
  expPanel.append(expBtn);
  content.append(expPanel);
}

const PAGES = {
  dashboard: loadDashboard,
  projects: loadProjects,
  literature: loadLiterature,
  ai: loadAi,
  notes: loadNotes,
  experiments: loadExperiments,
  datasets: loadDatasets,
  analysis: loadAnalysis,
  papers: loadPapers,
  library: loadLibrary,
  settings: loadSettings,
};

async function navigate(page) {
  if (!PAGES[page]) page = "dashboard";
  state.page = page;
  document.querySelectorAll("#navigation .nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === page);
  });
  $("sidebar")?.classList.remove("open");
  try {
    await PAGES[page]();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function checkApiHealth() {
  const pill = $("api-status");
  if (!pill) return;
  try {
    const res = await fetch(`${API_BASE}/health/live`);
    pill.textContent = res.ok ? "API Connected" : "API Degraded";
  } catch {
    pill.textContent = "API Offline";
  }
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("rakshika_theme", theme);
  const btn = $("theme-toggle");
  if (btn) btn.textContent = theme === "dark" ? "Switch to Light Theme" : "Switch to Dark Theme";
}

async function enterApp() {
  state.user = await api("/api/v1/auth/me");
  $("user-label").textContent = `${state.user.display_name} (${state.user.email})`;
  $("login-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  await checkApiHealth();
  await navigate(state.page);
}

function showLogin() {
  $("app-view").classList.add("hidden");
  $("login-view").classList.remove("hidden");
}

let pendingAuth = null;

function setLoginMode(mode) {
  $("login-form")?.classList.toggle("hidden", mode !== "login");
  $("mfa-form")?.classList.toggle("hidden", mode !== "mfa");
  $("forgot-form")?.classList.toggle("hidden", mode !== "forgot");
  $("login-error").textContent = "";
  const heading = $("login-heading");
  if (heading) {
    heading.textContent = mode === "mfa" ? "Verify Your Identity" : mode === "forgot" ? "Password Recovery" : "Welcome Back";
  }
}

async function submitPrimaryLogin(extra = {}) {
  const email = (pendingAuth?.email ?? $("email").value.trim());
  const password = (pendingAuth?.password ?? $("password").value);
  const payload = { email, password, ...extra };
  const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const code = err.detail?.code;
    if (code === "MFA_REQUIRED" && !extra.totp_code && !extra.recovery_code) {
      pendingAuth = { email, password };
      setLoginMode("mfa");
      $("totp-code")?.focus();
      return false;
    }
    throw new Error(typeof err.detail === "string" ? err.detail : err.detail?.message || "Sign-in failed.");
  }
  const data = await res.json();
  pendingAuth = null;
  saveTokens(data.access_token, data.refresh_token);
  await enterApp();
  return true;
}

function wireEvents() {
  applyTheme(localStorage.getItem("rakshika_theme") || "light");
  $("theme-toggle")?.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(cur === "dark" ? "light" : "dark");
  });
  $("menu-open")?.addEventListener("click", () => $("sidebar")?.classList.add("open"));
  $("menu-close")?.addEventListener("click", () => $("sidebar")?.classList.remove("open"));
  document.querySelectorAll("#navigation .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.page));
  });

  // Password visibility toggle
  $("toggle-password")?.addEventListener("click", () => {
    const pw = $("password");
    const btn = $("toggle-password");
    if (!pw || !btn) return;
    const show = pw.type === "password";
    pw.type = show ? "text" : "password";
    btn.textContent = show ? "Hide" : "Show";
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });

  // Forgot password & MFA navigation
  $("forgot-password-link")?.addEventListener("click", () => {
    $("forgot-status").textContent = "";
    $("forgot-email").value = $("email").value.trim();
    setLoginMode("forgot");
  });
  $("forgot-back-btn")?.addEventListener("click", () => setLoginMode("login"));
  $("mfa-back-btn")?.addEventListener("click", () => {
    pendingAuth = null;
    $("totp-code").value = "";
    setLoginMode("login");
  });

  // Primary email/password login
  $("login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    const btn = $("login-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Signing in…"; }
    try {
      await submitPrimaryLogin();
    } catch (err) {
      $("login-error").textContent = err.message;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Sign In"; }
    }
  });

  // MFA challenge step (shown only when required)
  $("mfa-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    const code = $("totp-code").value.trim();
    if (!code) { $("login-error").textContent = "Enter your verification code."; return; }
    const btn = $("mfa-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Verifying…"; }
    try {
      const extra = /^\d{6}$/.test(code) ? { totp_code: code } : { recovery_code: code };
      await submitPrimaryLogin(extra);
    } catch (err) {
      $("login-error").textContent = err.message;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Verify and Sign In"; }
    }
  });

  // Forgot password request (non-enumerating)
  $("forgot-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    $("forgot-status").textContent = "";
    const btn = $("forgot-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Submitting…"; }
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/forgot-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: $("forgot-email").value.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Request failed.");
      $("forgot-status").textContent = data.message || "Request received.";
    } catch (err) {
      $("login-error").textContent = err.message;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Request Reset"; }
    }
  });

  $("logout")?.addEventListener("click", async () => {
    try {
      await api("/api/v1/auth/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    pendingAuth = null;
    saveTokens(null, null);
    state.user = null;
    setLoginMode("login");
    showLogin();
  });
}

const GOOGLE_ERROR_MESSAGES = {
  cancelled: "Google Sign-In was cancelled.",
  missing_code: "Google did not return an authorization code.",
  missing_state: "Your sign-in session expired or cookies were blocked. Please try again.",
  invalid_state: "Your sign-in session expired or was invalid. Please try again.",
  state_mismatch: "Security check (state mismatch) failed. Please try again.",
  token_exchange_failed: "Google token exchange failed. Please try again.",
  invalid_id_token: "Google ID token verification failed.",
  invalid_nonce: "Security check (nonce mismatch) failed. Please try again.",
  email_not_verified: "Your Google account email must be verified to sign in.",
  workspace_conflict: "Multiple workspaces match this account. Contact your administrator.",
  account_not_linked: "No active Rakshika account is linked to that Google email.",
};

async function initGoogleSignIn() {
  const btn = $("google-login-btn");
  const hint = $("google-login-hint");
  if (!btn || !hint) return;
  try {
    const res = await fetch(`${API_BASE}/api/v1/auth/google/status`);
    if (!res.ok) throw new Error("unavailable");
    const status = await res.json();
    if (status.enabled) {
      btn.disabled = false;
      hint.textContent = "";
      btn.addEventListener("click", () => {
        window.location.assign(`${API_BASE}/api/v1/auth/google/login`);
      });
    } else {
      btn.disabled = true;
      hint.textContent = status.message || "Google Sign-In is unavailable on this server.";
    }
  } catch {
    btn.disabled = true;
    hint.textContent = "Google Sign-In is unavailable on this server.";
  }
}

function handleGoogleCallbackFragment() {
  const hash = window.location.hash || "";
  if (!hash.startsWith("#google_auth=") && !hash.startsWith("#google_error=")) return false;
  history.replaceState(null, "", window.location.pathname + window.location.search);
  if (hash.startsWith("#google_error=")) {
    const code = decodeURIComponent(hash.slice("#google_error=".length));
    $("login-error").textContent = GOOGLE_ERROR_MESSAGES[code] || "Google Sign-In failed.";
    return false;
  }
  const encoded = hash.slice("#google_auth=".length);
  const params = new URLSearchParams(decodeURIComponent(encoded));
  const access = params.get("access_token");
  const refresh = params.get("refresh_token");
  if (access && refresh) {
    saveTokens(access, refresh);
    return true;
  }
  $("login-error").textContent = "Google Sign-In returned incomplete session tokens.";
  return false;
}

window.addEventListener("DOMContentLoaded", async () => {
  wireEvents();
  wireCommandPalette();
  const googleSignedIn = handleGoogleCallbackFragment();
  initGoogleSignIn();
  if (googleSignedIn || state.token) {
    try {
      await enterApp();
    } catch {
      saveTokens(null, null);
      showLogin();
    }
  } else {
    showLogin();
  }
});

// ---------------------------------------------------------------------------
// Power-User Command Palette (Ctrl+K / Cmd+K) + Instant Local RAG Jump
// ---------------------------------------------------------------------------
const CMDK_COMMANDS = [
  { group: "Navigate", label: "Research Dashboard", hint: "Overview", run: () => navigate("dashboard") },
  { group: "Navigate", label: "Research Projects", hint: "Plan & RQs", run: () => navigate("projects") },
  { group: "Navigate", label: "Literature Review", hint: "DOI / arXiv / Matrix", run: () => navigate("literature") },
  { group: "Navigate", label: "Raksha AI", hint: "AI Research Assistant", run: () => navigate("ai") },
  { group: "Navigate", label: "Research Notes", hint: "Evidence KB", run: () => navigate("notes") },
  { group: "Navigate", label: "Experiments", hint: "Runs & Compare", run: () => navigate("experiments") },
  { group: "Navigate", label: "Research Data", hint: "Datasets", run: () => navigate("datasets") },
  { group: "Navigate", label: "Analysis & Visualization", hint: "SVG Charts", run: () => navigate("analysis") },
  { group: "Navigate", label: "Research Papers", hint: "Editor & Overleaf", run: () => navigate("papers") },
  { group: "Navigate", label: "Research Library", hint: "Encrypted Files", run: () => navigate("library") },
  { group: "Navigate", label: "Research Settings", hint: "MFA & Providers", run: () => navigate("settings") },
  {
    group: "Preferences",
    label: "Toggle Light / Dark Theme",
    hint: "Appearance",
    run: () => {
      const cur = document.documentElement.getAttribute("data-theme") || "light";
      applyTheme(cur === "dark" ? "light" : "dark");
    },
  },
];

function wireCommandPalette() {
  const backdrop = $("cmdk-backdrop");
  const input = $("cmdk-input");
  const list = $("cmdk-list");
  const trigger = $("cmdk-trigger");
  if (!backdrop || !input || !list) return;
  let searchSeq = 0;

  function closePalette() {
    backdrop.classList.add("hidden");
    input.value = "";
  }

  function openPalette() {
    if ($("app-view")?.classList.contains("hidden")) return;
    backdrop.classList.remove("hidden");
    renderCommands("");
    input.focus();
  }

  async function renderCommands(rawQuery) {
    const q = rawQuery.trim().toLowerCase();
    const seq = ++searchSeq;
    list.replaceChildren();
    const filtered = CMDK_COMMANDS.filter(
      (c) => !q || c.label.toLowerCase().includes(q) || c.hint.toLowerCase().includes(q),
    );
    let lastGroup = "";
    for (const cmd of filtered) {
      if (cmd.group !== lastGroup) {
        lastGroup = cmd.group;
        list.append(node("div", "cmdk-group", lastGroup));
      }
      const btn = node("button", "cmdk-item");
      btn.type = "button";
      btn.append(node("span", "", cmd.label), node("small", "", cmd.hint));
      btn.addEventListener("click", () => { closePalette(); cmd.run(); });
      list.append(btn);
    }
    if (q.length >= 2 && state.token) {
      try {
        const res = await api(`/api/v1/research/search?q=${encodeURIComponent(rawQuery.trim())}&limit=5`);
        if (seq !== searchSeq) return;
        if (res.results?.length) {
          list.append(node("div", "cmdk-group", "Search Results (Local RAG)"));
          for (const hit of res.results) {
            const btn = node("button", "cmdk-item");
            btn.type = "button";
            btn.append(
              node("span", "", hit.title),
              node("small", "", `${hit.resource_type.replace("research_", "")} · ${hit.score}`),
            );
            btn.addEventListener("click", () => {
              closePalette();
              const target =
                hit.resource_type === "research_source"
                  ? "literature"
                  : hit.resource_type === "research_note"
                    ? "notes"
                    : "papers";
              navigate(target);
            });
            list.append(btn);
          }
        }
      } catch {
        /* ignore offline search errors inside palette */
      }
    }
    if (!list.children.length) list.append(node("div", "empty", "No matching commands or records."));
  }

  trigger?.addEventListener("click", openPalette);
  backdrop.addEventListener("click", (e) => { if (e.target === backdrop) closePalette(); });
  input.addEventListener("input", () => renderCommands(input.value));
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (backdrop.classList.contains("hidden")) openPalette();
      else closePalette();
    } else if (e.key === "Escape") {
      if (!backdrop.classList.contains("hidden")) closePalette();
      $("sidebar")?.classList.remove("open");
    }
  });
}
