const API_BASE =
  window.location.port === "3000" && ["localhost", "127.0.0.1"].includes(window.location.hostname)
    ? "http://127.0.0.1:8000"
    : window.location.origin;

const state = {
  token: sessionStorage.getItem("rakshika_access_token") || sessionStorage.getItem("uos_access_token"),
  refreshToken: sessionStorage.getItem("rakshika_refresh_token") || sessionStorage.getItem("uos_refresh_token"),
  user: null,
  page: "home",
  projectsCache: [],
  rakshaMessages: [],
  focusSubject: localStorage.getItem("rakshika_focus_subject") || "Cybersecurity",
  feedSource: localStorage.getItem("rakshika_feed_source") || "all",
  pendingRakshaPrompt: "",
};

function chatStorageKey() {
  const email = (state.user?.email || "anon").toLowerCase();
  return `rakshika_chat_${email}`;
}

function loadSavedChats() {
  try {
    const raw = localStorage.getItem(chatStorageKey());
    const parsed = raw ? JSON.parse(raw) : [];
    state.rakshaMessages = Array.isArray(parsed) ? parsed.slice(-40) : [];
  } catch {
    state.rakshaMessages = [];
  }
}

function persistChats() {
  try {
    localStorage.setItem(chatStorageKey(), JSON.stringify((state.rakshaMessages || []).slice(-40)));
  } catch {
    /* ignore quota errors */
  }
}

let deferredInstallPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
});
window.addEventListener("appinstalled", () => {
  deferredInstallPrompt = null;
  showToast("Rakshika installed successfully.");
});

function triggerPwaInstall() {
  if (deferredInstallPrompt) {
    deferredInstallPrompt.prompt();
    deferredInstallPrompt.userChoice.finally(() => { deferredInstallPrompt = null; });
    return;
  }
  showToast("To install Rakshika as an app: use your browser menu → 'Install app' / 'Add to Home screen'.");
}

function makeSvgIcon(pathMarkup, cls = "more-ico") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", cls);
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = pathMarkup;
  return svg;
}

const TOOL_ITEMS = [
  { page: "projects", title: "Projects", desc: "RQs & milestones", icon: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>' },
  { page: "literature", title: "Literature", desc: "DOI, arXiv & matrix", icon: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>' },
  { page: "notes", title: "Notes", desc: "Evidence & claims", icon: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>' },
  { page: "experiments", title: "Experiments", desc: "Runs & compare", icon: '<path d="M9 3h6"/><path d="M10 3v6.5L4.8 18A2 2 0 0 0 6.5 21h11a2 2 0 0 0 1.7-3L14 9.5V3"/>' },
  { page: "datasets", title: "Datasets", desc: "Checksums & schemas", icon: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>' },
  { page: "analysis", title: "Analysis", desc: "Charts & graphs", icon: '<path d="M3 3v18h18"/><path d="M7 16v-5"/><path d="M12 16V8"/><path d="M17 16v-3"/>' },
  { page: "papers", title: "Papers", desc: "Editor & Overleaf", icon: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/>' },
  { page: "library", title: "Library", desc: "Encrypted files", icon: '<path d="M4 4h4v16H4z"/><path d="M10 4h4v16h-4z"/><path d="M16 4l4 1-2 15-4-1z"/>' },
];

const BROAD_DISCIPLINES = [
  "Artificial Intelligence",
  "Medicine & Health",
  "Physics",
  "Economics",
  "Cybersecurity",
  "Climate Science",
  "Psychology",
  "Law & Policy",
];

function userFocusKey() {
  return `rakshika_focus_subject_${(state.user?.email || "default").toLowerCase()}`;
}

function userTopicsKey() {
  return `rakshika_recent_topics_${(state.user?.email || "default").toLowerCase()}`;
}

function getRecentTopics() {
  try {
    const raw = localStorage.getItem(userTopicsKey());
    const arr = raw ? JSON.parse(raw) : [];
    return Array.isArray(arr) ? arr.filter((t) => typeof t === "string" && t.trim().length >= 2) : [];
  } catch {
    return [];
  }
}

function rememberTopic(topic) {
  const cleaned = (topic || "").trim();
  if (cleaned.length < 2) return;
  const existing = getRecentTopics().filter((t) => t.toLowerCase() !== cleaned.toLowerCase());
  try {
    localStorage.setItem(userTopicsKey(), JSON.stringify([cleaned, ...existing].slice(0, 8)));
  } catch {
    /* ignore */
  }
}

function getPersonalizedSuggestions() {
  const seen = new Set();
  const out = [];
  const add = (val) => {
    const clean = (val || "").trim();
    if (clean.length < 2) return;
    const k = clean.toLowerCase();
    if (seen.has(k)) return;
    seen.add(k);
    out.push(clean);
  };
  // 1. Current user's active project domains (highest relevance!)
  for (const p of state.projectsCache || []) {
    if (p.domain) add(p.domain);
  }
  // 2. Current user's recent searched/selected focus topics
  for (const t of getRecentTopics()) add(t);
  // 3. Broad multidisciplinary fallback chips for new users
  for (const d of BROAD_DISCIPLINES) {
    if (out.length >= 8) break;
    add(d);
  }
  return out.slice(0, 8);
}

function renderDrawerRecentProjects() {
  const host = $("drawer-recent-projects");
  if (!host) return;
  host.replaceChildren();
  const items = state.projectsCache || [];
  if (!items.length) {
    host.append(node("span", "muted drawer-empty", "No projects yet"));
    return;
  }
  for (const p of items.slice(0, 12)) {
    const btn = node("button", "drawer-project-item", p.title);
    btn.type = "button";
    btn.addEventListener("click", () => navigate("projects"));
    host.append(btn);
  }
}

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
  renderDrawerRecentProjects();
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
// 1. Home — Subject-Based Research Feed (NO chat here — clean separation!)
// ---------------------------------------------------------------------------
async function loadHome() {
  const content = setContent("Home");

  // Subject Picker Card
  const picker = node("div", "subject-card");
  const head = node("div", "subject-card-head");
  head.append(
    node("h2", "", "Research Focus"),
    node("span", "muted", `Active subject: ${state.focusSubject}`),
  );
  const chips = node("div", "subject-chips");
  const customForm = node("form", "subject-input-row");
  const customInput = node("input");
  customInput.type = "text";
  customInput.value = state.focusSubject;
  customInput.placeholder = "Set any topic (e.g. Cybersecurity, LLM Agents, Zero Trust)…";
  const applyBtn = node("button", "primary", "Set Topic");
  applyBtn.type = "submit";
  customForm.append(customInput, applyBtn);

  const feedHost = node("div", "panel");
  const wsHost = node("div", "panel");
  const statsHost = node("div", "stats-strip");

  async function selectSubject(topic) {
    const cleaned = (topic || "").trim();
    if (cleaned.length < 2) {
      showToast("Enter at least 2 characters for your research subject.", true);
      return;
    }
    state.focusSubject = cleaned;
    localStorage.setItem(userFocusKey(), cleaned);
    localStorage.setItem("rakshika_focus_subject", cleaned);
    rememberTopic(cleaned);
    customInput.value = cleaned;
    head.lastChild.textContent = `Active subject: ${cleaned}`;
    renderSuggestionChips();
    await Promise.all([loadFeed(cleaned), loadWorkspaceMatches(cleaned)]);
  }

  function renderSuggestionChips() {
    chips.replaceChildren();
    for (const topic of getPersonalizedSuggestions()) {
      const chip = node("button", `subject-chip${topic.toLowerCase() === state.focusSubject.toLowerCase() ? " active" : ""}`, topic);
      chip.type = "button";
      chip.dataset.topic = topic;
      chip.addEventListener("click", () => selectSubject(topic));
      chips.append(chip);
    }
  }
  renderSuggestionChips();
  customForm.addEventListener("submit", (e) => {
    e.preventDefault();
    selectSubject(customInput.value);
  });

  const srcRow = node("div", "subject-chips");
  srcRow.style.marginTop = "2px";
  for (const [val, label] of [
    ["all", "Both (arXiv + OpenAlex)"],
    ["arxiv", "arXiv Preprints"],
    ["openalex", "OpenAlex Peer-Reviewed"],
  ]) {
    const sChip = node("button", `subject-chip${state.feedSource === val ? " active" : ""}`, label);
    sChip.type = "button";
    sChip.dataset.src = val;
    sChip.addEventListener("click", () => {
      state.feedSource = val;
      localStorage.setItem("rakshika_feed_source", val);
      srcRow.querySelectorAll(".subject-chip").forEach((b) => b.classList.toggle("active", b.dataset.src === val));
      loadFeed(state.focusSubject);
    });
    srcRow.append(sChip);
  }

  picker.append(head, chips, srcRow, customForm);

  // Calm Research Focus Timer (Pomodoro 25m / 15m / 5m)
  const timerCard = node("div", "timer-card");
  const timerLeft = node("div");
  const streakKey = `rakshika_pomodoro_done_${(state.user?.email || "default").toLowerCase()}`;
  const getDoneCount = () => Number(localStorage.getItem(streakKey) || "0") || 0;
  const timerLabel = node("span", "muted", `Focus Timer · ${getDoneCount()} session(s) completed`);
  const timerDigits = node("div", "timer-display", "25:00");
  timerLeft.append(timerLabel, timerDigits);

  const timerRight = node("div", "actions");
  let timerSeconds = 25 * 60;
  let timerHandle = null;
  const renderClock = () => {
    const mm = String(Math.floor(timerSeconds / 60)).padStart(2, "0");
    const ss = String(timerSeconds % 60).padStart(2, "0");
    timerDigits.textContent = `${mm}:${ss}`;
  };
  const stopClock = () => {
    if (timerHandle) { clearInterval(timerHandle); timerHandle = null; }
  };
  const startBtn = node("button", "primary", "Start");
  startBtn.type = "button";
  const resetBtn = node("button", "secondary", "Reset");
  resetBtn.type = "button";
  for (const [mins, lbl] of [[25, "25m"], [15, "15m"], [5, "5m Break"]]) {
    const pBtn = node("button", "secondary", lbl);
    pBtn.type = "button";
    pBtn.addEventListener("click", () => {
      stopClock();
      startBtn.textContent = "Start";
      timerSeconds = mins * 60;
      renderClock();
    });
    timerRight.append(pBtn);
  }
  startBtn.addEventListener("click", () => {
    if (timerHandle) {
      stopClock();
      startBtn.textContent = "Start";
      return;
    }
    startBtn.textContent = "Pause";
    timerHandle = setInterval(() => {
      if (timerSeconds <= 1) {
        stopClock();
        timerSeconds = 0;
        renderClock();
        startBtn.textContent = "Start";
        const nextDone = getDoneCount() + 1;
        localStorage.setItem(streakKey, String(nextDone));
        timerLabel.textContent = `Focus Timer · ${nextDone} session(s) completed`;
        showToast("Focus session complete! Great research progress.");
        return;
      }
      timerSeconds -= 1;
      renderClock();
    }, 1000);
  });
  resetBtn.addEventListener("click", () => {
    stopClock();
    startBtn.textContent = "Start";
    timerSeconds = 25 * 60;
    renderClock();
  });
  timerRight.append(startBtn, resetBtn);
  timerCard.append(timerLeft, timerRight);

  content.append(picker, timerCard, statsHost, feedHost, wsHost);

  async function loadFeed(topic) {
    const srcLabel = state.feedSource === "openalex" ? "OpenAlex" : state.feedSource === "all" ? "arXiv + OpenAlex" : "arXiv";
    feedHost.replaceChildren(
      node("h2", "", `Latest Research on ${topic} (${srcLabel})`),
      node("p", "muted", `Fetching real papers from ${srcLabel}…`),
    );
    try {
      const res = await api(`/api/v1/research/feed?topic=${encodeURIComponent(topic)}&source=${encodeURIComponent(state.feedSource)}&limit=8`);
      feedHost.replaceChildren(node("h2", "", `Latest Research on ${topic} (${srcLabel})`));
      if (!res.items?.length) {
        feedHost.append(empty(res.message || `No recent arXiv preprints found for '${topic}'.`));
        return;
      }
      const list = node("div", "list");
      for (const item of res.items) {
        const card = node("div", "list-card");
        const info = node("div");
        info.style.flex = "1";
        info.style.minWidth = "220px";
        const titleEl = node("h3", "", item.title);
        const authors = item.authors ? `${item.authors}${item.year ? ` · ${item.year}` : ""}` : (item.year ? String(item.year) : "arXiv");
        const summary = item.summary ? item.summary.slice(0, 260) + (item.summary.length > 260 ? "…" : "") : "";
        info.append(titleEl, node("p", "muted", authors));
        if (summary) info.append(node("p", "", summary));
        const meta = node("div", "meta-row");
        meta.append(badge(item.provenance || "arxiv"));
        if (item.url) {
          const link = node("a", "link-btn", "Open arXiv");
          link.href = item.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          meta.append(link);
        }
        info.append(meta);

        const acts = node("div", "actions");
        const saveBtn = node("button", "secondary", "+ Save to Literature");
        saveBtn.type = "button";
        saveBtn.addEventListener("click", async () => {
          saveBtn.disabled = true;
          try {
            await api("/api/v1/research/sources", {
              method: "POST",
              json: {
                title: item.title,
                authors: item.authors || "",
                year: item.year || null,
                venue: "arXiv",
                url: item.url || "",
                topic,
                source_type: "preprint",
                provenance: item.provenance || "arxiv",
                abstract_notes: item.summary || "",
                status: "reading",
              },
            });
            saveBtn.textContent = "Saved";
            showToast("Saved to Literature Review.");
            await loadStats();
          } catch (err) {
            saveBtn.disabled = false;
            showToast(err.message, true);
          }
        });
        acts.append(saveBtn);
        card.append(info, acts);
        list.append(card);
      }
      feedHost.append(list);
    } catch (err) {
      feedHost.replaceChildren(
        node("h2", "", `Latest Research on ${topic} (arXiv)`),
        empty(err.message || "Unable to load arXiv feed right now."),
      );
    }
  }

  async function loadWorkspaceMatches(topic) {
    wsHost.replaceChildren(
      node("h2", "", `In Your Workspace — "${topic}"`),
      node("p", "muted", "Checking local RAG index…"),
    );
    try {
      const res = await api(`/api/v1/research/search?q=${encodeURIComponent(topic)}&limit=6`);
      wsHost.replaceChildren(node("h2", "", `In Your Workspace — "${topic}"`));
      if (!res.results?.length) {
        wsHost.append(empty("No saved sources, notes, or papers match this subject yet. Save a preprint above to start building evidence."));
        return;
      }
      const list = node("div", "list");
      for (const hit of res.results) {
        const card = node("div", "list-card");
        const info = node("div");
        info.append(node("h3", "", hit.title), node("p", "", hit.snippet || ""));
        const meta = node("div", "meta-row");
        meta.append(
          badge(hit.resource_type.replace("research_", "")),
          badge(hit.evidence_status),
          badge(`score ${hit.score}`),
        );
        info.append(meta);
        card.append(info);
        list.append(card);
      }
      wsHost.append(list);
    } catch (err) {
      wsHost.replaceChildren(node("h2", "", "In Your Workspace"), empty(err.message));
    }
  }

  async function loadStats() {
    try {
      const data = await api("/api/v1/research/dashboard");
      const c = data.counts || {};
      statsHost.replaceChildren();
      for (const [label, value, target] of [
        ["Projects", c.projects || 0, "projects"],
        ["Literature", c.sources || 0, "literature"],
        ["Notes", c.notes || 0, "notes"],
        ["Experiments", c.experiments || 0, "experiments"],
        ["Datasets", c.datasets || 0, "datasets"],
        ["Papers", c.papers || 0, "papers"],
        ["Library", c.documents || 0, "library"],
      ]) {
        const pill = node("button", "stat-pill");
        pill.type = "button";
        pill.append(node("span", "", label), node("strong", "", String(value)));
        pill.addEventListener("click", () => navigate(target));
        statsHost.append(pill);
      }
    } catch {
      /* ignore stats failure on Home */
    }
  }

  await Promise.all([loadStats(), loadFeed(state.focusSubject), loadWorkspaceMatches(state.focusSubject)]);
}

// ---------------------------------------------------------------------------
// 1b. More — 2x4 Clean Tools Grid + Search + Grouped Settings
// ---------------------------------------------------------------------------
async function loadMore() {
  const content = setContent("More");

  const grid = node("div", "more-grid");
  for (const tool of TOOL_ITEMS) {
    const card = node("button", "more-card");
    card.type = "button";
    const textWrap = node("div");
    textWrap.append(node("strong", "", tool.title), node("small", "", tool.desc));
    card.append(textWrap, makeSvgIcon(tool.icon, "more-ico"));
    card.addEventListener("click", () => navigate(tool.page));
    grid.append(card);
  }
  content.append(grid);

  const searchPill = node("button", "more-search-pill");
  searchPill.type = "button";
  searchPill.append(
    makeSvgIcon('<circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>', "nav-svg"),
    node("span", "", "Search projects, papers, notes… (Ctrl K)"),
  );
  searchPill.addEventListener("click", () => $("cmdk-trigger")?.click());
  content.append(searchPill);

  const group1 = node("div", "settings-group");
  const addRow = (parent, iconPath, title, subtitle, onClick, isDanger = false) => {
    const row = node("button", `settings-row${isDanger ? " danger-row" : ""}`);
    row.type = "button";
    const left = node("div", "settings-row-left");
    left.append(makeSvgIcon(iconPath, "nav-svg"));
    const label = node("div");
    label.append(node("div", "", title));
    if (subtitle) label.append(node("small", "", subtitle));
    left.append(label);
    row.append(left, node("span", "settings-chevron", "›"));
    row.addEventListener("click", onClick);
    parent.append(row);
  };

  addRow(
    group1,
    '<circle cx="12" cy="8" r="4"/><path d="M4 20a8 8 0 0 1 16 0"/>',
    "Account & Sessions",
    state.user?.email || "Manage profile & active sessions",
    () => navigate("settings"),
  );
  addRow(
    group1,
    '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "Security & MFA",
    "Two-factor auth, audit & privacy",
    () => navigate("settings"),
  );
  addRow(
    group1,
    '<path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>',
    "AI Providers (Free / Paid)",
    "Ollama local, Aelyrix, or BYO endpoint",
    () => navigate("ai"),
  );
  content.append(group1);

  const group2 = node("div", "settings-group");
  addRow(
    group2,
    '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "Install Rakshika App",
    "Add to Android, iOS, or Desktop as a standalone app",
    triggerPwaInstall,
  );
  addRow(
    group2,
    '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "Export Full Workspace (.json)",
    "Zero vendor lock-in backup",
    () => downloadFile("/api/v1/research/export-all", "rakshika-workspace-export.json").catch((e) => showToast(e.message, true)),
  );
  const curTheme = document.documentElement.getAttribute("data-theme") || "light";
  addRow(
    group2,
    '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="M4.93 4.93l1.41 1.41"/><path d="M17.66 17.66l1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="M6.34 17.66l-1.41 1.41"/><path d="M19.07 4.93l-1.41 1.41"/>',
    `Theme: ${curTheme === "dark" ? "Dark" : "Light"}`,
    "Tap to switch appearance",
    () => {
      const next = (document.documentElement.getAttribute("data-theme") || "light") === "dark" ? "light" : "dark";
      applyTheme(next);
      loadMore();
    },
  );
  addRow(
    group2,
    '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>',
    "Sign out",
    "",
    async () => {
      try { await api("/api/v1/auth/logout", { method: "POST" }); } catch { /* ignore */ }
      pendingAuth = null;
      saveTokens(null, null);
      state.user = null;
      setLoginMode("login");
      showLogin();
    },
    true,
  );
  content.append(group2);
}

// ---------------------------------------------------------------------------
// 1c. Legacy dashboard alias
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
      const briefBtn = node("button", "secondary", "Export Brief (.md)"); briefBtn.type = "button";
      briefBtn.addEventListener("click", async () => {
        try {
          const ws = await api(`/api/v1/research/projects/${p.id}/workspace`);
          const md = [
            `# ${p.title}`,
            `- **Status:** ${p.status}`,
            `- **Domain:** ${p.domain || "Unspecified"}`,
            `- **Linked:** ${ws.sources.length} sources · ${ws.notes.length} notes · ${ws.experiments.length} experiments · ${ws.datasets.length} datasets · ${ws.papers.length} papers`,
            p.objectives ? `## Objectives\n${p.objectives}` : "",
            p.research_questions ? `## Research Questions\n${p.research_questions}` : "",
            p.hypotheses ? `## Hypotheses\n${p.hypotheses}` : "",
            p.methodology_plan ? `## Methodology Plan\n${p.methodology_plan}` : "",
          ].filter(Boolean).join("\n\n") + "\n";
          const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `rakshika-brief-${p.id}.md`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
          showToast("Project brief exported (.md).");
        } catch (err) { showToast(err.message, true); }
      });
      const act = node("div", "actions"); act.append(wsBtn, briefBtn, del);
      card.append(info, act);
      list.append(card);
    }
  }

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
  const gapBtn = node("button", "secondary", "Detect Research Gaps");
  const gapPanel = node("div", "panel hidden");
  gapBtn.addEventListener("click", async () => {
    try {
      const g = await api("/api/v1/research/gap-analysis");
      gapPanel.classList.remove("hidden");
      gapPanel.replaceChildren(
        node("h2", "", `Research Gap Report (${g.total_sources} source(s))`),
      );
      const metrics = node("div", "meta-row");
      metrics.append(
        badge(`Missing DOI: ${g.missing_doi}`),
        badge(`Missing Abstract: ${g.missing_abstract}`),
        badge(`Missing Venue: ${g.missing_venue}`),
      );
      gapPanel.append(metrics);
      const glist = node("div", "list");
      glist.style.marginTop = "10px";
      for (const line of g.gaps || []) {
        glist.append(node("div", "notice", line));
      }
      if (!g.gaps?.length) glist.append(empty("No obvious metadata or recency gaps detected."));
      gapPanel.append(glist);
    } catch (err) {
      showToast(err.message, true);
    }
  });
  const bibBtn = node("button", "secondary", "Export BibTeX (.bib)");
  bibBtn.addEventListener("click", () => downloadFile("/api/v1/research/sources/export?format=bibtex", "rakshika-references.bib").catch((e) => showToast(e.message, true)));
  const risBtn = node("button", "secondary", "Export RIS (.ris)");
  risBtn.addEventListener("click", () => downloadFile("/api/v1/research/sources/export?format=ris", "rakshika-references.ris").catch((e) => showToast(e.message, true)));
  actions.append(gapBtn, bibBtn, risBtn);
  head.append(actions);

  const panel = node("div", "panel");
  const boardWrap = node("div", "kanban-board");
  const litSearch = node("input");
  litSearch.type = "search";
  litSearch.placeholder = "Filter references by title, author, DOI, topic, or status…";
  litSearch.style.marginBottom = "10px";
  const litSearchRow = node("div", "search-bar");
  litSearchRow.append(litSearch);
  const list = node("div", "list");
  const matrixWrap = node("div", "table-wrap");
  panel.append(head, gapPanel, node("h2", "", "Reading Board (Kanban)"), boardWrap, node("h2", "", "All References"), litSearchRow, list, node("h2", "", "Literature Comparison Matrix"), matrixWrap);
  content.append(panel);

  let allSourcesCache = [];
  litSearch.addEventListener("input", () => {
    const q = litSearch.value.trim().toLowerCase();
    for (const card of list.children) {
      if (!card.dataset.haystack) continue;
      card.classList.toggle("hidden", Boolean(q) && !card.dataset.haystack.includes(q));
    }
  });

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
    const normCounts = new Map();
    const doiCounts = new Map();
    for (const item of data.items) {
      const nt = (item.title || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, " ");
      if (nt) normCounts.set(nt, (normCounts.get(nt) || 0) + 1);
      const nd = (item.doi || "").trim().toLowerCase();
      if (nd) doiCounts.set(nd, (doiCounts.get(nd) || 0) + 1);
    }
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
      info.style.flex = "1";
      info.style.minWidth = "220px";
      info.append(node("h3", "", s.title), node("p", "", `${s.authors || "Unknown"}${s.year ? ` · ${s.year}` : ""}${s.venue ? ` · ${s.venue}` : ""}`));
      const meta = node("div", "meta-row");
      meta.append(badge(s.status), badge(s.source_type));
      if (s.doi) meta.append(badge(`DOI: ${s.doi}`));
      if (s.topic) meta.append(badge(s.topic));
      const _nt = (s.title || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, " ");
      const _nd = (s.doi || "").trim().toLowerCase();
      if ((_nt && (normCounts.get(_nt) || 0) > 1) || (_nd && (doiCounts.get(_nd) || 0) > 1)) {
        meta.append(badge("Duplicate", "review"));
      }
      info.append(meta);
      const citeDrawer = node("div", "cite-drawer hidden");
      const citeBtn = node("button", "secondary", "Cite"); citeBtn.type = "button";
      citeBtn.addEventListener("click", () => {
        if (!citeDrawer.classList.contains("hidden")) { citeDrawer.classList.add("hidden"); return; }
        const authors = s.authors || "Unknown Author";
        const yr = s.year || "n.d.";
        const venue = s.venue || "Unpublished";
        const doiTxt = s.doi ? ` https://doi.org/${s.doi}` : "";
        const key = `${(authors.split(",")[0] || "ref").replace(/[^A-Za-z0-9]/g, "").slice(0, 12)}${s.year || ""}`;
        const formats = [
          ["APA 7", `${authors} (${yr}). ${s.title}. ${venue}.${doiTxt}`],
          ["IEEE", `${authors}, "${s.title}," ${venue}, ${yr}.${doiTxt}`],
          ["MLA 9", `${authors}. "${s.title}." ${venue}, ${yr}.${doiTxt}`],
          ["Chicago", `${authors}. "${s.title}." ${venue} (${yr}).${doiTxt}`],
          ["BibTeX", `@article{${key}, title={${s.title}}, author={${authors}}, year={${yr}}, journal={${venue}}${s.doi ? `, doi={${s.doi}}` : ""}}`],
        ];
        citeDrawer.replaceChildren();
        for (const [label, text] of formats) {
          const row = node("div", "cite-row");
          const txt = node("span", "");
          txt.append(node("strong", "", `${label}: `), node("span", "", text));
          const cp = node("button", "secondary", "Copy"); cp.type = "button";
          cp.addEventListener("click", async () => {
            if (navigator.clipboard) await navigator.clipboard.writeText(text).catch(() => {});
            showToast(`${label} citation copied!`);
          });
          row.append(txt, cp);
          citeDrawer.append(row);
        }
        citeDrawer.classList.remove("hidden");
      });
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
      rightActions.append(citeBtn, stSel, del);
      card.dataset.haystack = `${s.title || ""} ${s.authors || ""} ${s.doi || ""} ${s.topic || ""} ${s.venue || ""} ${s.status || ""}`.toLowerCase();
      card.append(info, rightActions, citeDrawer);
      list.append(card);
    }
    // Render 4-column Reading Board (Kanban)
    boardWrap.replaceChildren();
    const cols = [
      ["to_read", "To Read"],
      ["reading", "Reading"],
      ["reviewed", "Reviewed"],
      ["cited", "Cited"],
    ];
    for (const [colKey, colTitle] of cols) {
      const colItems = data.items.filter((x) => x.status === colKey);
      const col = node("div", "kanban-col");
      const ch = node("div", "kanban-col-head");
      ch.append(node("span", "", colTitle), badge(String(colItems.length)));
      col.append(ch);
      for (const item of colItems.slice(0, 12)) {
        const kc = node("div", "kanban-card");
        kc.append(node("strong", "", item.title.slice(0, 68)));
        const moveRow = node("div", "kanban-move-row");
        for (const [destKey, destLabel] of cols) {
          if (destKey === colKey) continue;
          const mb = node("button", "secondary", `→ ${destLabel}`);
          mb.type = "button";
          mb.addEventListener("click", async () => {
            try {
              await api(`/api/v1/research/sources/${item.id}`, { method: "PATCH", json: { status: destKey } });
              await render();
            } catch (err) { showToast(err.message, true); }
          });
          moveRow.append(mb);
        }
        kc.append(moveRow);
        col.append(kc);
      }
      if (!colItems.length) col.append(node("span", "muted", "Empty"));
      boardWrap.append(col);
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
// 4. Raksha — Dedicated AI Research Chat & Grounded Q&A
// ---------------------------------------------------------------------------
async function loadAi() {
  const content = setContent("Raksha");
  const shell = node("div", "raksha-shell");

  const headCard = node("div", "raksha-head-card");
  const identity = node("div", "raksha-identity");
  identity.append(node("div", "raksha-avatar", "R"));
  const idText = node("div");
  idText.append(
    node("strong", "", "Raksha"),
    node("small", "", "Source-grounded AI · Zero fake citations"),
  );
  identity.append(idText);
  const headActs = node("div", "actions");
  const exportChatBtn = node("button", "secondary", "Export .md");
  exportChatBtn.type = "button";
  exportChatBtn.addEventListener("click", () => {
    if (!state.rakshaMessages?.length) { showToast("No chat messages to export yet.", true); return; }
    const lines = ["# Raksha Research Session", ""];
    for (const m of state.rakshaMessages) {
      lines.push(m.role === "user" ? `### You\n${m.text}\n` : `### Raksha (${m.status || "reply"})\n${m.text}\n`);
      if (m.citations?.length) {
        lines.push("**Citations:**");
        for (const c of m.citations) lines.push(`- ${c.title} (${c.citation_hint || c.provenance || "source"})`);
        lines.push("");
      }
    }
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "raksha-chat-export.md";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast("Raksha chat exported (.md).");
  });
  const newChatBtn = node("button", "secondary", "New Chat");
  newChatBtn.type = "button";
  const cfgToggle = node("button", "secondary", "Model & API Key");
  cfgToggle.type = "button";
  headActs.append(exportChatBtn, newChatBtn, cfgToggle);
  headCard.append(identity, headActs);
  shell.append(headCard);

  // Clean BYOK Multi-Provider Selector (Gemini, ChatGPT, Claude, DeepSeek, Groq, OpenRouter, Local RAG)
  const byokPanel = node("div", "panel hidden");
  byokPanel.append(
    node("h2", "", "Choose AI Model (Free or Paid — Your Own API Key)"),
    node("p", "muted", "Your API key stays ONLY in this browser tab (sessionStorage) and is NEVER saved on Rakshika's server or database."),
  );
  const byokProvSel = node("select");
  const byokModelInput = node("input");
  byokModelInput.type = "text";
  byokModelInput.placeholder = "Model name (optional)";
  const byokKeyInput = node("input");
  byokKeyInput.type = "password";
  byokKeyInput.autocomplete = "off";
  byokKeyInput.placeholder = "Paste API key here (leave empty for Local RAG)";
  const byokKeyLink = node("a", "link-btn", "Get API key");
  byokKeyLink.target = "_blank";
  byokKeyLink.rel = "noopener noreferrer";
  byokKeyLink.classList.add("hidden");
  const byokSaveRow = node("div", "actions");
  const byokSaveBtn = node("button", "primary", "Use This Model");
  byokSaveBtn.type = "button";
  const byokClearBtn = node("button", "secondary", "Clear Key");
  byokClearBtn.type = "button";
  const byokRememberLabel = node("label", "muted");
  byokRememberLabel.style.display = "inline-flex";
  byokRememberLabel.style.alignItems = "center";
  byokRememberLabel.style.gap = "6px";
  byokRememberLabel.style.margin = "4px 0 8px";
  const byokRememberCheck = node("input");
  byokRememberCheck.type = "checkbox";
  byokRememberCheck.style.width = "auto";
  byokRememberLabel.append(byokRememberCheck, node("span", "", "Remember key on this personal device (don't ask again)"));
  byokSaveRow.append(byokSaveBtn, byokClearBtn, byokKeyLink);
  const byokFormRow = node("div", "form-row");
  byokFormRow.append(labeledField("AI Provider", byokProvSel), labeledField("Model", byokModelInput));
  byokPanel.append(byokFormRow, labeledField("API Key (never saved on server)", byokKeyInput), byokRememberLabel, byokSaveRow);

  const byokCatalog = [
    { id: "local_rag", label: "Local RAG (Offline · Free)", default_model: "rakshika-local-rag-v1", requires_key: false, key_url: "" },
    { id: "gemini", label: "Google Gemini (Free / Paid)", default_model: "gemini-2.5-flash", requires_key: true, key_url: "https://aistudio.google.com/apikey" },
    { id: "groq", label: "Groq (Free Tier / Fast)", default_model: "llama-3.3-70b-versatile", requires_key: true, key_url: "https://console.groq.com/keys" },
    { id: "openrouter", label: "OpenRouter (Free & Paid Models)", default_model: "deepseek/deepseek-r1:free", requires_key: true, key_url: "https://openrouter.ai/keys" },
    { id: "openai", label: "OpenAI / ChatGPT (Paid)", default_model: "gpt-4o-mini", requires_key: true, key_url: "https://platform.openai.com/api-keys" },
    { id: "anthropic", label: "Anthropic Claude (Paid)", default_model: "claude-3-5-haiku-latest", requires_key: true, key_url: "https://console.anthropic.com/settings/keys" },
    { id: "deepseek", label: "DeepSeek (Paid / Low-cost)", default_model: "deepseek-chat", requires_key: true, key_url: "https://platform.deepseek.com/api_keys" },
  ];
  for (const p of byokCatalog) {
    const o = node("option", "", p.label);
    o.value = p.id;
    byokProvSel.append(o);
  }
  const getByokStore = (key) => sessionStorage.getItem(key) || localStorage.getItem(key) || "";
  function loadByokState() {
    const prov = getByokStore("rakshika_byok_provider") || "local_rag";
    const meta = byokCatalog.find((p) => p.id === prov) || byokCatalog[0];
    byokProvSel.value = meta.id;
    byokModelInput.value = getByokStore("rakshika_byok_model") || meta.default_model;
    const savedLocal = localStorage.getItem(`rakshika_byok_key_${meta.id}`) || "";
    const savedSession = sessionStorage.getItem(`rakshika_byok_key_${meta.id}`) || "";
    byokKeyInput.value = savedSession || savedLocal;
    byokRememberCheck.checked = Boolean(savedLocal);
    byokKeyInput.disabled = !meta.requires_key;
    byokModelInput.disabled = !meta.requires_key;
    byokRememberCheck.disabled = !meta.requires_key;
    if (meta.key_url) {
      byokKeyLink.href = meta.key_url;
      byokKeyLink.classList.remove("hidden");
    } else {
      byokKeyLink.classList.add("hidden");
    }
    idText.lastChild.textContent = meta.requires_key
      ? `${meta.label.split(" (")[0]} · ${byokModelInput.value || meta.default_model}`
      : "Source-grounded AI · Local RAG (Free)";
  }
  byokProvSel.addEventListener("change", () => {
    const meta = byokCatalog.find((p) => p.id === byokProvSel.value) || byokCatalog[0];
    byokModelInput.value = meta.default_model;
    const savedLocal = localStorage.getItem(`rakshika_byok_key_${meta.id}`) || "";
    byokKeyInput.value = sessionStorage.getItem(`rakshika_byok_key_${meta.id}`) || savedLocal;
    byokRememberCheck.checked = Boolean(savedLocal);
    byokKeyInput.disabled = !meta.requires_key;
    byokModelInput.disabled = !meta.requires_key;
    byokRememberCheck.disabled = !meta.requires_key;
    if (meta.key_url) {
      byokKeyLink.href = meta.key_url;
      byokKeyLink.classList.remove("hidden");
    } else {
      byokKeyLink.classList.add("hidden");
    }
  });
  byokSaveBtn.addEventListener("click", () => {
    const meta = byokCatalog.find((p) => p.id === byokProvSel.value) || byokCatalog[0];
    if (meta.requires_key && byokKeyInput.value.trim().length < 8) {
      showToast(`Enter a valid API key for ${meta.label}.`, true);
      return;
    }
    const targetStore = byokRememberCheck.checked ? localStorage : sessionStorage;
    const otherStore = byokRememberCheck.checked ? sessionStorage : localStorage;
    targetStore.setItem("rakshika_byok_provider", meta.id);
    targetStore.setItem("rakshika_byok_model", byokModelInput.value.trim() || meta.default_model);
    otherStore.removeItem("rakshika_byok_provider");
    otherStore.removeItem("rakshika_byok_model");
    if (meta.requires_key) {
      targetStore.setItem(`rakshika_byok_key_${meta.id}`, byokKeyInput.value.trim());
      otherStore.removeItem(`rakshika_byok_key_${meta.id}`);
    }
    loadByokState();
    byokPanel.classList.add("hidden");
    showToast(`Active model set to ${meta.label}.`);
  });
  byokClearBtn.addEventListener("click", () => {
    const prov = byokProvSel.value;
    sessionStorage.removeItem(`rakshika_byok_key_${prov}`);
    localStorage.removeItem(`rakshika_byok_key_${prov}`);
    sessionStorage.removeItem("rakshika_byok_provider");
    localStorage.removeItem("rakshika_byok_provider");
    sessionStorage.removeItem("rakshika_byok_model");
    localStorage.removeItem("rakshika_byok_model");
    loadByokState();
    showToast("API key cleared from this device.");
  });
  loadByokState();
  shell.append(byokPanel);

  // Quick prompt pills
  const templates = node("div", "cite-chips");
  const composerInput = node("input");
  composerInput.type = "text";
  composerInput.required = true;
  composerInput.placeholder = "Message Raksha… (answered from your saved research)";
  for (const [label, text] of [
    ["RQ Analysis", "Analyze the clarity, scope, and measurability of: "],
    ["Gap Summary", "What research gaps exist in my saved sources?"],
    ["Reviewer #2", "List threats to validity and weak assumptions in my draft"],
    ["Methodology Check", "Check reproducibility: seeds, environment, metrics, limitations"],
    ["Abstract Outline", "Suggest an IMRaD outline from my verified notes"],
  ]) {
    const chip = node("button", "subject-chip", label);
    chip.type = "button";
    chip.addEventListener("click", () => {
      composerInput.value = text;
      composerInput.focus();
    });
    templates.append(chip);
  }

  // Chat stream
  const stream = node("div", "chat-stream");
  function renderStream() {
    stream.replaceChildren();
    if (!state.rakshaMessages.length) {
      const welcome = node("div", "chat-bubble assistant");
      welcome.append(
        node("div", "", "Hi! Ask me anything about your saved literature, notes, or drafts. I only cite real evidence in your workspace and never invent references."),
      );
      stream.append(welcome);
      return;
    }
    for (const msg of state.rakshaMessages) {
      const bubble = node("div", `chat-bubble ${msg.role}`);
      bubble.append(node("div", "", msg.text));
      if (msg.role === "assistant") {
        const meta = node("div", "meta-row");
        if (msg.status) meta.append(badge(msg.status));
        if (msg.text) {
          const saveNoteBtn = node("button", "secondary", "Save as Note");
          saveNoteBtn.type = "button";
          saveNoteBtn.style.fontSize = "11px";
          saveNoteBtn.style.padding = "3px 8px";
          saveNoteBtn.addEventListener("click", async () => {
            try {
              await api("/api/v1/research/notes", {
                method: "POST",
                json: {
                  title: (msg.question || "Raksha Insight").slice(0, 140),
                  body: msg.text,
                  category: "finding",
                  evidence_status: msg.status === "source_derived" ? "source_derived" : "hypothesis",
                  tags: ["raksha"],
                },
              });
              saveNoteBtn.textContent = "Saved";
              saveNoteBtn.disabled = true;
              showToast("Saved to Research Notes.");
            } catch (err) {
              showToast(err.message, true);
            }
          });
          meta.append(saveNoteBtn);
        }
        bubble.append(meta);
        if (msg.citations?.length) {
          const cites = node("div", "chat-citations");
          for (const c of msg.citations) {
            const item = node("div", "chat-cite-item");
            item.append(
              node("strong", "", c.title),
              node("span", "muted", c.snippet || ""),
            );
            const cm = node("div", "meta-row");
            cm.append(badge(c.evidence_status), badge(`score ${c.score}`), badge(c.citation_hint || c.provenance));
            item.append(cm);
            cites.append(item);
          }
          bubble.append(cites);
        }
      }
      stream.append(bubble);
    }
    stream.scrollTop = stream.scrollHeight;
  }
  loadSavedChats();
  newChatBtn.addEventListener("click", () => {
    state.rakshaMessages = [];
    persistChats();
    renderStream();
    showToast("Started a new Raksha chat.");
  });
  renderStream();

  // Floating composer
  const composer = node("form", "chat-composer");
  const plusBtn = node("button", "circle-btn", "+");
  plusBtn.type = "button";
  plusBtn.title = "Configure AI providers";
  plusBtn.setAttribute("aria-label", "Configure AI providers");
  const sendBtn = node("button", "chat-send-btn", "Send");
  sendBtn.type = "submit";
  composer.append(plusBtn, composerInput, sendBtn);

  composer.addEventListener("submit", async (e) => {
    e.preventDefault();
    const question = composerInput.value.trim();
    if (!question) return;
    composerInput.value = "";
    state.rakshaMessages.push({ role: "user", text: question });
    persistChats();
    renderStream();
    sendBtn.disabled = true;
    sendBtn.textContent = "…";
    try {
      const activeProv = getByokStore("rakshika_byok_provider") || "local_rag";
      const activeModel = getByokStore("rakshika_byok_model") || "";
      const activeKey = getByokStore(`rakshika_byok_key_${activeProv}`) || "";
      const res = await api("/api/v1/research/chat", {
        method: "POST",
        json: {
          question,
          provider: activeProv,
          model: activeModel || null,
          api_key: activeKey,
        },
      });
      state.rakshaMessages.push({
        role: "assistant",
        question,
        text: res.answer || "Checked your workspace evidence.",
        status: res.answer_status,
        citations: res.citations || [],
      });
    } catch (err) {
      state.rakshaMessages.push({
        role: "assistant",
        question,
        text: err.message || "Unable to query Raksha right now.",
        status: "unknown",
        citations: [],
      });
    } finally {
      sendBtn.disabled = false;
      sendBtn.textContent = "Send";
      persistChats();
      renderStream();
    }
  });
  if (state.pendingRakshaPrompt) {
    composerInput.value = state.pendingRakshaPrompt;
    state.pendingRakshaPrompt = "";
    composerInput.focus();
  }

  // Collapsible provider config & runs panel
  const advancedWrap = node("div", "hidden");
  const provForm = node("form", "panel");
  provForm.append(node("h2", "", "Configure Raksha Provider (Local Free or Optional Paid BYO)"));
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
  runForm.append(node("h2", "", "Submit Screened LLM Task"));
  const providerSel = node("select"); providerSel.required = true;
  const taskType = node("select");
  for (const t of ["summarize", "classify", "qa_review", "draft_work_item"]) {
    const o = node("option", "", t); o.value = t; taskType.append(o);
  }
  const prompt = node("textarea"); prompt.required = true; prompt.placeholder = "Prompt screened for prompt injection and redacted before saving…";
  const submitRun = node("button", "primary", "Submit to Raksha"); submitRun.type = "submit";
  const rr = node("div", "form-row"); rr.append(labeledField("Provider", providerSel), labeledField("Task type", taskType));
  runForm.append(rr, labeledField("Research prompt", prompt), submitRun);

  const runsPanel = node("div", "panel");
  runsPanel.append(node("h2", "", "Recent Raksha Runs"));
  const runsList = node("div", "list");
  runsPanel.append(runsList);
  advancedWrap.append(provForm, runForm, runsPanel);

  const toggleAdv = () => byokPanel.classList.toggle("hidden");
  cfgToggle.addEventListener("click", toggleAdv);
  plusBtn.addEventListener("click", toggleAdv);

  shell.append(stream, templates, composer, advancedWrap);
  content.append(shell);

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
  const exportNotesBtn = node("button", "secondary", "Export Notes (.md)");
  exportNotesBtn.type = "button";
  exportNotesBtn.addEventListener("click", async () => {
    try {
      const data = await api("/api/v1/research/notes?limit=200");
      if (!data.items?.length) { showToast("No notes to export yet.", true); return; }
      const sections = ["# Rakshika Research Notes", ""];
      for (const n of data.items) {
        const tagTxt = Array.isArray(n.tags) && n.tags.length ? n.tags.map((t) => `#${t}`).join(" ") : "";
        sections.push(`## ${n.title}`);
        sections.push(`- **Category:** ${n.category} · **Evidence:** ${n.evidence_status}${tagTxt ? ` · ${tagTxt}` : ""}`);
        if (n.body) sections.push(`\n${n.body}`);
        sections.push("");
      }
      const blob = new Blob([sections.join("\n")], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "rakshika-notes.md";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showToast(`Exported ${data.items.length} note(s) to Markdown.`);
    } catch (err) { showToast(err.message, true); }
  });
  filterRow.append(noteSearch, noteFilter, applyFilter, exportNotesBtn);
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
      const sections = [p.abstract, p.introduction, p.related_work, p.methodology, p.results, p.discussion, p.limitations, p.conclusion];
      const filledCount = sections.filter((txt) => (txt || "").trim().length > 0).length;
      const wordCount = sections.join(" ").trim().split(/\s+/).filter(Boolean).length;
      const readMins = Math.max(1, Math.round(wordCount / 200));
      const meta = node("div", "meta-row");
      meta.append(
        badge(p.status),
        badge(`v${p.version}`),
        badge(`${wordCount} words · ~${readMins} min read`),
        badge(`${filledCount}/8 sections`, filledCount === 8 ? "pass" : "review"),
      );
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
      const zipStyleSel = node("select");
      zipStyleSel.style.width = "auto";
      zipStyleSel.style.padding = "5px 8px";
      zipStyleSel.setAttribute("aria-label", "LaTeX template style");
      for (const [val, lbl] of [
        ["plain", "Standard"],
        ["ieee", "IEEE"],
        ["acm", "ACM"],
        ["apa", "APA"],
      ]) {
        const opt = node("option", "", lbl);
        opt.value = val;
        zipStyleSel.append(opt);
      }
      const zipBtn = node("button", "secondary", "Overleaf (.zip)");
      zipBtn.addEventListener("click", () => {
        const st = zipStyleSel.value;
        downloadFile(`/api/v1/research/papers/${p.id}/export?format=overleaf_zip&style=${st}`, `rakshika-${st}-${p.id}.zip`).catch((e) => showToast(e.message, true));
      });
      const md = node("button", "secondary", "Markdown (.md)");
      md.addEventListener("click", () => downloadFile(`/api/v1/research/papers/${p.id}/export?format=markdown`, `${p.id}.md`).catch((e) => showToast(e.message, true)));
      const tex = node("button", "secondary", "LaTeX (.tex)");
      tex.addEventListener("click", () => {
        const st = zipStyleSel.value;
        downloadFile(`/api/v1/research/papers/${p.id}/export?format=latex&style=${st}`, `${p.id}-${st}.tex`).catch((e) => showToast(e.message, true));
      });
      const auditBtn = node("button", "secondary", "Claim Audit");
      auditBtn.addEventListener("click", async () => {
        try {
          const a = await api(`/api/v1/research/papers/${p.id}/claim-audit`);
          detailPanel.classList.remove("hidden");
          detailPanel.replaceChildren(
            node("h2", "", `Claim → Evidence Proof Check: ${p.title}`),
          );
          const m = node("div", "meta-row");
          m.append(
            badge(`Proof Score: ${a.proof_score}%`, a.proof_score >= 80 ? "pass" : "review"),
            badge(`Cited: ${a.cited_claims}/${a.total_claims}`),
            badge(`Needs Citation: ${a.uncited_claims}`, a.uncited_claims > 0 ? "fail" : "pass"),
          );
          detailPanel.append(m);
          if (a.missing_citation_keys?.length) {
            detailPanel.append(node("div", "notice", `Missing BibTeX keys referenced in text: ${a.missing_citation_keys.join(", ")}`));
          }
          const clist = node("div", "list");
          clist.style.marginTop = "10px";
          for (const it of a.items || []) {
            const c = node("div", "list-card");
            const inf = node("div");
            inf.append(node("h3", "", `${it.section} · ${it.status === "cited" ? "Cited" : "Needs Citation"}`), node("p", "", it.sentence));
            c.append(inf, badge(it.status === "cited" ? "cited" : "fail"));
            clist.append(c);
          }
          if (!a.items?.length) clist.append(empty("No quantitative or causal claim sentences detected yet."));
          detailPanel.append(clist);
        } catch (err) {
          showToast(err.message, true);
        }
      });
      const rev2Btn = node("button", "secondary", "Reviewer #2");
      rev2Btn.addEventListener("click", async () => {
        state.pendingRakshaPrompt =
          `Act as a strict IEEE/ACM Reviewer #2. Audit this draft paper ("${p.title}") for missing baselines, unsupported claims, threats to validity, weak limitations, and reproducibility gaps.\n\n` +
          `ABSTRACT:\n${(p.abstract || "").slice(0, 600)}\n\n` +
          `METHODOLOGY:\n${(p.methodology || "").slice(0, 600)}\n\n` +
          `RESULTS:\n${(p.results || "").slice(0, 600)}`;
        await navigate("ai");
      });
      const reproBtn = node("button", "secondary", "Repro Bundle (.zip)");
      reproBtn.addEventListener("click", () => {
        const st = zipStyleSel.value;
        downloadFile(`/api/v1/research/papers/${p.id}/reproducibility-bundle?style=${st}`, `rakshika-repro-${p.id}.zip`).catch((e) => showToast(e.message, true));
      });
      actions.append(auditBtn, rev2Btn, reproBtn, zipStyleSel);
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
      const sumBtn = node("button", "primary", "Summarize with Raksha");
      sumBtn.addEventListener("click", async () => {
        try {
          const ext = await api(`/api/v1/shared/documents/${d.id}/extract-text`);
          if (!ext.text) {
            showToast("No extractable text found in this file (e.g., scanned PDF or image).", true);
            return;
          }
          state.pendingRakshaPrompt = `Summarize this research file ("${d.title}") with key findings, methodology, and limitations:\n\n${ext.text.slice(0, 1400)}`;
          await navigate("ai");
        } catch (err) { showToast(err.message, true); }
      });
      actions.append(sumBtn);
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

  // Installable App (PWA)
  const appPanel = node("div", "panel");
  appPanel.append(
    node("h2", "", "Install Rakshika App (Android, iOS & Desktop)"),
    node("p", "muted", "Install Rakshika as a standalone Progressive Web App directly from your browser. A signed native APK or desktop installer requires a separate mobile/desktop build keystore."),
  );
  const installBtn = node("button", "primary", "Install Rakshika App");
  installBtn.type = "button";
  installBtn.addEventListener("click", triggerPwaInstall);
  appPanel.append(installBtn);
  content.append(appPanel);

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
  home: loadHome,
  more: loadMore,
  dashboard: loadHome,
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

const MORE_SUBPAGES = new Set(["projects", "literature", "notes", "experiments", "datasets", "analysis", "papers", "library", "settings"]);

function closeDrawer() {
  $("sidebar")?.classList.remove("open");
  $("drawer-backdrop")?.classList.add("hidden");
}

function openDrawer() {
  $("sidebar")?.classList.add("open");
  $("drawer-backdrop")?.classList.remove("hidden");
}

async function navigate(page) {
  if (!PAGES[page]) page = "home";
  state.page = page;
  const activeTab = page === "home" || page === "dashboard" ? "home" : page === "ai" ? "ai" : "more";
  document.querySelectorAll("#navigation .nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === activeTab);
  });
  document.querySelectorAll("#bottom-nav .bottom-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === activeTab);
  });
  $("back-to-more")?.classList.toggle("hidden", !MORE_SUBPAGES.has(page));
  closeDrawer();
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
  const savedFocus = localStorage.getItem(userFocusKey());
  if (savedFocus) state.focusSubject = savedFocus;
  else state.focusSubject = "Artificial Intelligence";
  loadSavedChats();
  const avatar = $("avatar-btn");
  if (avatar) {
    const raw = (state.user.display_name || state.user.email || "R").trim();
    avatar.textContent = raw.slice(0, 2).toUpperCase();
    avatar.title = `${state.user.display_name} (${state.user.email})`;
  }
  $("login-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  await checkApiHealth();
  await refreshProjectsCache();
  await navigate(state.page);
}

function showLogin() {
  $("app-view").classList.add("hidden");
  $("login-view").classList.remove("hidden");
}

let pendingAuth = null;

function setLoginMode(mode) {
  $("login-form")?.classList.toggle("hidden", mode !== "login");
  $("register-form")?.classList.toggle("hidden", mode !== "register");
  $("mfa-form")?.classList.toggle("hidden", mode !== "mfa");
  $("forgot-form")?.classList.toggle("hidden", mode !== "forgot");
  $("login-error").textContent = "";
  const heading = $("login-heading");
  if (heading) {
    heading.textContent =
      mode === "register"
        ? "Create Your Account"
        : mode === "mfa"
          ? "Verify Your Identity"
          : mode === "forgot"
            ? "Password Recovery"
            : "Welcome Back";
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
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  $("theme-toggle")?.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(cur === "dark" ? "light" : "dark");
  });
  $("menu-open")?.addEventListener("click", openDrawer);
  $("menu-close")?.addEventListener("click", closeDrawer);
  $("drawer-backdrop")?.addEventListener("click", closeDrawer);
  $("back-to-more")?.addEventListener("click", () => navigate("more"));
  $("avatar-btn")?.addEventListener("click", () => navigate("settings"));
  $("drawer-new-btn")?.addEventListener("click", () => navigate("projects"));
  $("drawer-search-btn")?.addEventListener("click", () => { closeDrawer(); $("cmdk-trigger")?.click(); });
  $("drawer-settings-btn")?.addEventListener("click", () => navigate("settings"));
  document.querySelectorAll("#navigation .nav-item, #bottom-nav .bottom-tab").forEach((btn) => {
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

  // Create Account / Register navigation & submit
  $("create-account-link")?.addEventListener("click", () => setLoginMode("register"));
  $("register-back-btn")?.addEventListener("click", () => setLoginMode("login"));
  $("toggle-reg-password")?.addEventListener("click", () => {
    const pw = $("reg-password");
    const btn = $("toggle-reg-password");
    if (!pw || !btn) return;
    const show = pw.type === "password";
    pw.type = show ? "text" : "password";
    btn.textContent = show ? "Hide" : "Show";
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
  $("register-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    const displayName = $("reg-name").value.trim();
    const email = $("reg-email").value.trim();
    const password = $("reg-password").value;
    if (displayName.length < 2) { $("login-error").textContent = "Enter your full name."; return; }
    if (password.length < 10) { $("login-error").textContent = "Password must be at least 10 characters."; return; }
    const btn = $("register-submit");
    if (btn) { btn.disabled = true; btn.textContent = "Creating account…"; }
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ display_name: displayName, email, password }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const msg = typeof data.detail === "string"
          ? data.detail
          : Array.isArray(data.detail)
            ? data.detail[0]?.msg || "Registration failed."
            : "Registration failed.";
        throw new Error(msg);
      }
      saveTokens(data.access_token, data.refresh_token);
      await enterApp();
      showToast("Welcome to Rakshika! Your private research workspace is ready.");
    } catch (err) {
      $("login-error").textContent = err.message;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Create Account"; }
    }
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
  { group: "Navigate", label: "Home", hint: "Subject Research Feed", run: () => navigate("home") },
  { group: "Navigate", label: "Raksha AI", hint: "Grounded Research Chat", run: () => navigate("ai") },
  { group: "Navigate", label: "More", hint: "All Tools & Settings", run: () => navigate("more") },
  { group: "Tools", label: "Research Projects", hint: "Plan & RQs", run: () => navigate("projects") },
  { group: "Tools", label: "Literature Review", hint: "DOI / arXiv / Matrix", run: () => navigate("literature") },
  { group: "Tools", label: "Research Notes", hint: "Evidence KB", run: () => navigate("notes") },
  { group: "Tools", label: "Experiments", hint: "Runs & Compare", run: () => navigate("experiments") },
  { group: "Tools", label: "Research Data", hint: "Datasets", run: () => navigate("datasets") },
  { group: "Tools", label: "Analysis & Visualization", hint: "SVG Charts", run: () => navigate("analysis") },
  { group: "Tools", label: "Research Papers", hint: "Editor & Overleaf", run: () => navigate("papers") },
  { group: "Tools", label: "Research Library", hint: "Encrypted Files", run: () => navigate("library") },
  { group: "Tools", label: "Research Settings", hint: "MFA & Providers", run: () => navigate("settings") },
  { group: "App", label: "Install Rakshika App", hint: "PWA standalone install", run: triggerPwaInstall },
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
      closeDrawer();
    }
  });
}
