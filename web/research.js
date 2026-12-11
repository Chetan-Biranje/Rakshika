"use strict";

const el = (id) => document.getElementById(id);
const key = "rakshika-research-prototype-v1:" + browserDraftOwner();

function browserDraftOwner() {
  const token = sessionStorage.getItem("uos_access_token");
  if (!token) return "anonymous";
  try {
    const encoded = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const account = JSON.parse(atob(encoded)).sub;
    if (typeof account === "string" && account) return account;
  } catch {
    // Unknown token formats never reuse the anonymous draft.
  }
  return "unidentified-account";
}
const empty = () => ({question: "", sources: [], evidence: [], findings: []});

function initialProject() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key));
    if (saved && typeof saved.question === "string" &&
        ["sources", "evidence", "findings"].every((name) => Array.isArray(saved[name]))) {
      return saved;
    }
  } catch {
    el("status").textContent = "Could not restore the previous session.";
  }
  return empty();
}

const project = initialProject();

function renderList(id, rows, label) {
  el(id).replaceChildren(...rows.map((row) => {
    const item = document.createElement("li");
    item.textContent = label(row);
    return item;
  }));
}

function renderOptions(id, rows, label) {
  const select = el(id);
  const previous = select.value;
  select.replaceChildren(new Option("Choose an item", ""), ...rows.map((row, index) =>
    new Option(label(row), String(index))));
  if ([...select.options].some((option) => option.value === previous)) select.value = previous;
}

const line = (value) => String(value).replace(/\s+/g, " ").trim();
const escapeMarkdown = (value) => line(value).replace(/[\\`*_{}\[\]<>#|~]/g, "\\$&");

function markdown() {
  const rows = (items, formatter) => items.length ? items.map(formatter).join("\n") : "None recorded.";
  return [
    "# Rakshika research report",
    "## Research question\n\n" + (escapeMarkdown(project.question) || "No question recorded."),
    "## Sources\n\n" + rows(project.sources, (item, index) =>
      "- S" + (index + 1) + " · " + escapeMarkdown(item.title) + " — " + item.url),
    "## Evidence\n\n" + rows(project.evidence, (item, index) =>
      "- E" + (index + 1) + " · " + escapeMarkdown(item.note) + " (source S" + (item.source + 1) + ")"),
    "## Findings\n\n" + rows(project.findings, (item, index) =>
      "- F" + (index + 1) + " · " + escapeMarkdown(item.note) + " (evidence E" + (item.evidence + 1) + ")"),
  ].join("\n\n") + "\n";
}

function render() {
  const sourceLabel = (row) => row.title;
  const noteLabel = (row) => row.note;
  renderList("source-list", project.sources, (row) => row.title + " — " + row.url);
  renderList("evidence-list", project.evidence, (row) => row.note + " — " + project.sources[row.source].title);
  renderList("finding-list", project.findings, (row) => row.note + " — " + project.evidence[row.evidence].note);
  renderOptions("evidence-source", project.sources, sourceLabel);
  renderOptions("finding-evidence", project.evidence, noteLabel);
  el("preview").value = markdown();
  for (const collection of ["sources", "evidence", "findings"]) {
    el("activity-" + collection).value = project[collection].length;
  }
}

function save() {
  try {
    sessionStorage.setItem(key, JSON.stringify(project));
  } catch {
    el("status").textContent = "Session storage is unavailable. Export your current report to keep a copy.";
  }
  render();
}

function addRow(formId, collection, read) {
  el(formId).addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      project[collection].push(read(new FormData(form)));
      form.reset();
      el("status").textContent = "Added to the research report.";
      save();
    } catch (error) {
      el("status").textContent = error.message;
    }
  });
}

function requiredText(fields, name) {
  const value = fields.get(name).trim();
  if (!value) throw new Error("Enter a value before adding the item.");
  return value;
}

addRow("source-form", "sources", (fields) => {
  const url = new URL(requiredText(fields, "url"));
  if (!["https:", "http:"].includes(url.protocol) || url.username || url.password) {
    throw new Error("Use a public HTTP or HTTPS source URL without credentials.");
  }
  return {title: requiredText(fields, "title"), url: url.href};
});
addRow("evidence-form", "evidence", (fields) =>
  ({source: Number(fields.get("source")), note: requiredText(fields, "note")}));
addRow("finding-form", "findings", (fields) =>
  ({evidence: Number(fields.get("evidence")), note: requiredText(fields, "note")}));

el("load-demo").addEventListener("click", () => {
  if (project.question || project.sources.length || project.evidence.length || project.findings.length) {
    el("status").textContent = "The example loads only into a blank session.";
    return;
  }
  project.question = "Does a denied cross-organization rename leave the project unchanged?";
  project.sources.push({
    title: "API authorization demo and regression tests",
    url: "https://github.com/Chetan-Biranje/Chetan-Biranje/tree/main/research/api-authorization-demo",
  });
  project.evidence.push({
    source: 0,
    note: "All three unit test methods passed in the Python 3.12 verification of commit 9fdf146. The permission matrix checks twelve role and action combinations and reads persisted state.",
  });
  project.findings.push({
    evidence: 0,
    note: "In the synthetic demo, a denied cross-organization rename did not change the stored project name.",
  });
  el("question").value = project.question;
  save();
});

el("question").value = project.question;
el("question").addEventListener("input", (event) => {
  project.question = event.target.value;
  save();
});

el("export").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([markdown()], {type: "text/markdown;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "rakshika-research-report.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

el("cite").addEventListener("click", () => {
  el("citation-text").value = "Biranje, C. (n.d.). Rakshika (prototype 0.2.0) [Computer software]. https://github.com/Chetan-Biranje/Universal-OS";
  el("citation-status").textContent = "";
  el("citation").showModal();
});

el("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(el("citation-text").value);
    el("citation-status").textContent = "Citation copied.";
  } catch {
    el("citation-text").select();
    el("citation-status").textContent = "Copy the selected citation text.";
  }
});

render();

const taplineForm = el("tapline-form");
const taplineStatus = el("tapline-status");
const taplineResults = el("tapline-results");
const apiOrigin = location.port === "3000" && ["localhost", "127.0.0.1"].includes(location.hostname)
  ? "http://127.0.0.1:8000" : location.origin;

function showSearchResults(results) {
  taplineResults.replaceChildren(...results.map((source) => {
    const row = document.createElement("li");
    const link = document.createElement("a");
    link.href = source.url;
    link.textContent = source.title;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const add = document.createElement("button");
    add.type = "button";
    add.textContent = "Add source";
    add.disabled = project.sources.some((item) => item.url === source.url);
    add.addEventListener("click", () => {
      if (!project.sources.some((item) => item.url === source.url)) {
        project.sources.push(source);
        save();
      }
      add.disabled = true;
      taplineStatus.textContent = "Source added.";
    });
    row.append(link, document.createTextNode(" "), add);
    return row;
  }));
}

taplineForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = new FormData(taplineForm);
  const query = fields.get("query").trim();
  const token = sessionStorage.getItem("uos_access_token");
  if (!token || !query) {
    taplineStatus.textContent = token ? "Enter a public search query." : "Sign in before searching.";
    return;
  }
  const button = taplineForm.querySelector("button");
  button.disabled = true;
  taplineResults.replaceChildren();
  taplineStatus.textContent = "Searching…";
  try {
    const response = await fetch(apiOrigin + "/api/v1/research/search", {
      method: "POST",
      headers: {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
      body: JSON.stringify({engine: fields.get("engine"), query}),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Search failed.");
    showSearchResults(data);
    taplineStatus.textContent = data.length ? data.length + " results available." : "No sources found.";
  } catch (error) {
    taplineStatus.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

let draftRevision = 0;
let draftToken = null;
const loadDraft = el("load-draft");
const saveDraft = el("save-draft");
const syncStatus = el("sync-status");

async function syncDraft(method) {
  const token = sessionStorage.getItem("uos_access_token");
  if (!token) {
    syncStatus.textContent = "Sign in through the workspace console first.";
    return;
  }
  if (method === "GET" && (project.question || project.sources.length ||
      project.evidence.length || project.findings.length) &&
      !window.confirm("Loading replaces the active browser draft. Continue?")) return;
  if (token !== draftToken) draftRevision = 0;
  loadDraft.disabled = true;
  saveDraft.disabled = true;
  syncStatus.textContent = method === "GET" ? "Loading…" : "Saving…";
  const previousDocument = JSON.stringify(project);
  try {
    const response = await fetch(apiOrigin + "/api/v1/research/draft", {
      method,
      headers: {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
      body: method === "PUT" ? JSON.stringify({revision: draftRevision, document: project}) : undefined,
      cache: "no-store",
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "Check the draft size and sign-in.");
    }
    if (method === "GET" && data.document && previousDocument !== JSON.stringify(project)) {
      syncStatus.textContent = "Your draft changed while loading. Load again to replace it.";
      return;
    }
    draftToken = token;
    draftRevision = data.revision;
    if (method === "GET" && data.document) {
      Object.assign(project, data.document);
      el("question").value = project.question;
      save();
    }
    syncStatus.textContent = method === "PUT" ? "Draft saved to your account." :
      data.document ? "Saved draft loaded." : "This account has no saved draft.";
  } catch (error) {
    syncStatus.textContent = error.message;
  } finally {
    loadDraft.disabled = false;
    saveDraft.disabled = false;
  }
}

loadDraft.addEventListener("click", () => syncDraft("GET"));
saveDraft.addEventListener("click", () => syncDraft("PUT"));

const reviewForm = el("review-form");
const reviewQuestion = reviewForm.elements.namedItem("question");
const reviewEvidence = reviewForm.elements.namedItem("evidence");
const startReview = el("start-review");

startReview.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = new FormData(startReview).get("question").trim();
  if (!question) {
    el("start-status").textContent = "Enter a research question to continue.";
    return;
  }
  el("start-status").textContent = "";
  reviewQuestion.value = question;
  location.hash = "raksha";
  showWorkspaceView();
  reviewEvidence.focus();
});

el("use-review-question").addEventListener("click", () => {
  const question = reviewQuestion.value.trim();
  if (!question) {
    el("review-status").textContent = "Enter a question before adding it to your draft.";
    return;
  }
  if (project.question && question !== project.question &&
      !window.confirm("Replace the current draft question?")) return;
  project.question = question;
  el("question").value = question;
  save();
  el("status").textContent = "Question added to your draft. Save to account to open it on another device.";
  location.hash = "project";
});

function appendReviewMessage(author, content) {
  const item = document.createElement("article");
  const label = document.createElement("strong");
  const text = document.createElement("p");
  item.className = author === "You" ? "review-message from-researcher" : "review-message";
  label.textContent = author;
  text.textContent = content;
  item.append(label, text);
  el("review-conversation").append(item);
}

reviewForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const token = sessionStorage.getItem("uos_access_token");
  const status = el("review-status");
  if (!token) {
    status.textContent = "Sign in through the workspace console first.";
    return;
  }
  const fields = new FormData(reviewForm);
  const question = fields.get("question").trim();
  const evidence = fields.get("evidence").trim();
  if (!question || !evidence) {
    status.textContent = "Enter a question and the notes you want to send.";
    return;
  }
  const button = reviewForm.querySelector("button");
  button.disabled = true;
  status.textContent = "Reviewing notes…";
  try {
    const response = await fetch(apiOrigin + "/api/v1/research/review", {
      method: "POST",
      headers: {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
      body: JSON.stringify({question, evidence}),
      cache: "no-store",
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Review failed.");
    if (typeof data.review !== "string" || !data.review.trim()) throw new Error("No review was returned.");
    appendReviewMessage("You", question);
    appendReviewMessage("Raksha AI", data.review);
    status.textContent = "Review ready. Check suggested findings against the original evidence.";
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

function showWorkspaceView() {
  const target = location.hash.slice(1);
  const view = ["home", "raksha", "activity"].includes(target) ? target : target ? "workspace" : "home";
  document.querySelectorAll("[data-view]").forEach((panel) => {
    panel.hidden = panel.id !== view;
  });
  document.querySelectorAll(".workspace-tabs a").forEach((link) => {
    if (link.hash === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  const section = document.getElementById(target);
  if (section && target !== view) section.scrollIntoView({block: "start"});
  else if (target === view) window.scrollTo(0, 0);
}

window.addEventListener("hashchange", showWorkspaceView);
showWorkspaceView();


const researchMenu = el("research-menu");
const menuButton = el("open-research-menu");

menuButton.addEventListener("click", () => {
  researchMenu.showModal();
  menuButton.setAttribute("aria-expanded", "true");
});

researchMenu.addEventListener("close", () => {
  menuButton.setAttribute("aria-expanded", "false");
});

researchMenu.querySelectorAll('a[href^="#"]').forEach((link) => {
  link.addEventListener("click", (event) => {
    researchMenu.close();
    if (location.hash === link.hash) {
      event.preventDefault();
      showWorkspaceView();
    }
  });
});
