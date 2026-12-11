const API_BASE = window.location.port === "3000" && ["localhost", "127.0.0.1"].includes(window.location.hostname) ? "http://127.0.0.1:8000" : window.location.origin;
const state = { token: sessionStorage.getItem("uos_access_token"), user: null, page: "workspace" };
const $ = (id) => document.getElementById(id);
// The unlocked key and plaintext queue live only in memory.
let attendanceVault = null;
let attendanceQueue = [];
let attendanceAssignments = [];
let attendanceBusy = false;
let attendanceEpoch = 0;
let siteWorkerVault = null;
let siteWorkerEntries = [];

function clearAttendanceSession() {
  siteWorkerVault?.lock();
  siteWorkerVault = null;
  siteWorkerEntries = [];
  attendanceEpoch++;
  attendanceVault?.lock();
  attendanceVault = null;
  attendanceQueue = [];
  attendanceAssignments = [];
  attendanceBusy = false;
}

async function loadAttendanceSync() {
  const content = setContent("Assigned attendance");
  const token = state.token;
  const epoch = attendanceEpoch;
  const current = () => state.token === token && attendanceEpoch === epoch;
  const active = () => content.isConnected && current();
  const notice = node("div","notice","Development preview. Open your encrypted vault after online sign-in. Saved drafts survive reload, but you must sign in online and unlock again. Entries older than seven days cannot sync. No photo or GPS collection.");
  const message = node("p","muted");
  message.setAttribute("role","status");
  const unlockForm = node("form","panel");
  const password = node("input"); password.type = "password"; password.required = true;
  password.minLength = 16; password.maxLength = 256; password.autocomplete = "off";
  const unlock = node("button","primary","Open or create encrypted vault"); unlock.type = "submit";
  unlockForm.append(labeledField("Separate vault passphrase (16+ characters)",password),unlock);
  const lock = node("button","secondary","Lock vault"); lock.type = "button";
  const form = node("form","panel");
  const assignment = node("select"); assignment.required = true;
  const day = node("input"); day.type = "date"; day.required = true;
  const minutes = node("input"); minutes.type = "number"; minutes.min = "0";
  minutes.max = "1440"; minutes.step = "1"; minutes.required = true;
  const add = node("button","primary","Save attendance draft"); add.type = "submit";
  const refresh = node("button","secondary","Refresh assignments"); refresh.type = "button";
  const sync = node("button","secondary","Sync saved entries"); sync.type = "button";
  const list = node("div","list");
  form.append(labeledField("Assigned employee and site",assignment),labeledField("Work date",day),
    labeledField("Minutes worked",minutes),add);
  content.append(notice,unlockForm,lock,refresh,message,form,sync,list);

  function render() {
    const opened = Boolean(attendanceVault);
    unlockForm.hidden = opened;
    unlock.disabled = attendanceBusy;
    lock.disabled = !opened || attendanceBusy;
    refresh.disabled = !opened || attendanceBusy;
    const selectedId = assignment.value;
    assignment.replaceChildren();
    for (const item of attendanceAssignments) {
      const option = node("option","",item.employee_id+" · "+item.site_code);
      option.value = item.id;
      assignment.append(option);
    }
    if (attendanceAssignments.some(item=>item.id===selectedId)) assignment.value = selectedId;
    add.disabled = !opened || attendanceBusy || attendanceAssignments.length === 0 || attendanceQueue.length >= 100;
    sync.disabled = !opened || attendanceBusy || attendanceQueue.length === 0;
    list.replaceChildren();
    if (!opened) { list.append(empty("Vault locked.")); return; }
    for (const entry of attendanceQueue) {
      const expired = attendanceVault.expired(entry);
      const row = listCard(entry.body.employee_id+" · "+entry.body.work_date,
        entry.body.site_code+" · "+entry.body.minutes_worked+" minutes · "+(expired?"Expired; discard or recreate":"Saved locally"));
      const remove = node("button","secondary","Discard draft"); remove.type = "button";
      remove.disabled = attendanceBusy;
      remove.addEventListener("click",async()=>{
        if (!active() || attendanceBusy) return;
        attendanceBusy = true; render();
        try {
          await replaceQueue(attendanceQueue.filter(item=>item!==entry));
          if(active()) message.textContent = "Draft discarded.";
        } catch(err) {if(active()) message.textContent = err.message;}
        finally {if(current()) attendanceBusy=false; if(active()) render();}
      });
      row.append(remove); list.append(row);
    }
    if (!attendanceQueue.length) list.append(empty("No pending entries."));
  }

  async function replaceQueue(next) {
    const vault = attendanceVault;
    if (!current() || !vault) throw Error("Vault is locked.");
    await vault.save(next);
    if (!current() || attendanceVault !== vault) throw Error("Attendance session changed.");
    attendanceQueue = next;
  }

  async function refreshAssignments() {
    if (!active() || attendanceBusy || !attendanceVault) return;
    attendanceBusy = true; render();
    try {
      const data = await api("/api/v1/attendance-sync/assignments?limit=100");
      if (!active()) return;
      attendanceAssignments = data.items;
      message.textContent = data.next_offset === null ? "Assignments refreshed." : "First 100 assignments shown.";
    } catch(err) {
      if(active()) {
        attendanceAssignments = [];
        message.textContent = "Refresh unavailable: "+err.message;
      }
    } finally {if(current()) attendanceBusy=false; if(active()) render();}
  }

  unlockForm.addEventListener("submit",async event=>{
    event.preventDefault();
    if (!active() || attendanceBusy || attendanceVault || !state.user) return;
    attendanceBusy = true; render();
    let opened;
    try {
      opened = await UOSAttendanceVault.open(state.user,password.value);
      if (!active()) {opened.lock(); return;}
      attendanceVault = opened;
      attendanceQueue = opened.entries.slice();
      message.textContent = "Encrypted vault opened.";
    } catch(err) {if(active()) message.textContent = err.message;}
    finally {password.value=""; if(current()) attendanceBusy=false; if(active()) render();}
    if(active() && attendanceVault && navigator.onLine) await refreshAssignments();
  });
  lock.addEventListener("click",()=>{
    if(!active() || attendanceBusy) return;
    clearAttendanceSession();
    loadAttendanceSync();
  });
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    if (!active() || attendanceBusy || !attendanceVault || attendanceQueue.length >= 100) return;
    const selected = attendanceAssignments.find(item=>item.id===assignment.value);
    const worked = Number(minutes.value);
    if (!selected || !Number.isInteger(worked) || worked < 0 || worked > 1440 || !day.value) return;
    if (attendanceQueue.some(entry=>entry.body.employee_id===selected.employee_id && entry.body.work_date===day.value)) {
      message.textContent = "This employee/day is already queued."; return;
    }
    attendanceBusy = true; render();
    try {
      await replaceQueue([...attendanceQueue,{body:{event_id:crypto.randomUUID(),employee_id:selected.employee_id,
        site_code:selected.site_code,work_date:day.value,minutes_worked:worked},queuedAt:Date.now()}]);
      if(active()) message.textContent = "Encrypted draft saved; sync when connected.";
    } catch(err) {if(active()) message.textContent=err.message;}
    finally {if(current()) attendanceBusy=false; if(active()) render();}
  });
  refresh.addEventListener("click",refreshAssignments);
  sync.addEventListener("click",async()=>{
    if (!active() || attendanceBusy || !attendanceVault) return;
    attendanceBusy = true; render();
    try {
      for (const entry of [...attendanceQueue]) {
        if (!active()) break;
        if(attendanceVault.expired(entry)) {
          message.textContent="An expired draft must be reviewed and discarded or recreated."; break;
        }
        try {
          const receipt = await api("/api/v1/attendance-sync/events",{method:"POST",body:JSON.stringify(entry.body)});
          if (!current()) break;
          if (receipt.event_id !== entry.body.event_id || !receipt.attendance_id) throw Error("Unexpected sync receipt.");
          // Persist removal only after a matching receipt. If storage fails,
          // keep the event ID so the next request is a safe server-side replay.
          await replaceQueue(attendanceQueue.filter(item=>item!==entry));
          if(active()) message.textContent="Attendance receipt confirmed.";
        } catch(err) {
          if(active()) message.textContent="Sync paused: "+err.message;
          break;
        }
        if(active()) render();
      }
    } finally {if(current()) attendanceBusy=false; if(active()) render();}
  });
  render();
  if (attendanceVault && navigator.onLine) await refreshAssignments();
}

const escapeText = (value) => String(value ?? "");
function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}
async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");
  if (options.body) headers.set("Content-Type", "application/json");
  if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
  const response = await fetch(`${API_BASE}${path}`, {...options, headers, cache:"no-store", redirect:"error"});
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data?.detail?.message || data?.error?.message || data?.detail || `Request failed (${response.status})`);
  return data;
}
function showLogin(message = "") {
  $("login-view").classList.remove("hidden");
  $("app-view").classList.add("hidden");
  $("login-error").textContent = message;
}
function showApp() {
  $("login-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  $("user-label").textContent = state.user?.email || "Signed in";
  navigate(state.page);
}
$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login-error").textContent = "";
  try {
    const result = await api("/api/v1/auth/login", {method:"POST", body:JSON.stringify({
      tenant_slug:$("tenant-slug").value.trim(), email:$("email").value.trim(), password:$("password").value
    })});
    clearAttendanceSession();
    state.token = result.access_token;
    sessionStorage.setItem("uos_access_token", state.token);
    state.user = await api("/api/v1/auth/me");
    showApp();
  } catch (error) { showLogin(error.message); }
});
$("logout").addEventListener("click", async () => {
  clearAttendanceSession();
  $("page-content").replaceChildren();
  let message = "";
  try { await api("/api/v1/auth/logout", {method:"POST"}); }
  catch { message = "Local sign-out completed; server revocation could not be confirmed."; }
  clearAttendanceSession();
  state.token = null; state.user = null; sessionStorage.removeItem("uos_access_token");
  $("page-content").replaceChildren(); $("password").value = ""; showLogin(message);
});
$("app-view").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-page]");
  if (!button) return;
  $("workspace-tools").open = false;
  navigate(button.dataset.page);
});
function navigate(page) {
  state.page = page;
  document.querySelectorAll(".nav-item[data-page]").forEach((item) => {
    const selected = item.dataset.page === page;
    item.classList.toggle("active", selected);
    if (selected) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
  renderPage();
}
function setContent(title) {
  $("page-title").textContent = title;
  // Keep late responses from replacing another page or a signed-out session.
  const content = node("div");
  $("page-content").replaceChildren(content);
  return content;
}
function card(title, value, hint) {
  const item = node("article", "metric");
  item.append(node("span", "", title), node("strong", "", value), node("span", "", hint));
  return item;
}
function listCard(title, detail, actionLabel, onAction) {
  const item = node("article", "list-card");
  const info = node("div");
  info.append(node("h3", "", title), node("p", "", detail));
  item.append(info);
  if (actionLabel) {
    const actions = node("div", "actions");
    const button = node("button", "secondary", actionLabel);
    button.type = "button"; button.addEventListener("click", onAction); actions.append(button); item.append(actions);
  }
  return item;
}
function empty(text) { return node("div", "empty", text); }
function workspaceLink(label, page, className = "secondary") {
  const button = node("button", className, label);
  button.type = "button";
  button.dataset.page = page;
  return button;
}

async function loadWorkspace() {
  const content = setContent("Workspace");
  const modules = node("div", "workspace-grid");
  const links = [
    ["Code-Raksha", "Manage workflow drafts and automation.", "automation", "code"],
    ["Research", "Browse enabled research and workspaces.", "launcher", "research"],
    ["Business", "Open department work queues.", "departments", "business"],
    ["Personal", "Open your organization’s shared projects.", "projects", "personal"]
  ];
  for (const [title, description, page, art] of links) {
    const button = workspaceLink("", page, "workspace-card module-" + art);
    const image = node("img");
    image.src = "/art/" + art + ".webp";
    image.alt = "";
    const copy = node("span", "workspace-copy");
    copy.append(node("strong", "", title), node("span", "", description));
    button.append(image, copy, node("span", "card-arrow", "›"));
    button.lastElementChild.setAttribute("aria-hidden", "true");
    modules.append(button);
  }
  const panel = node("section", "panel workspace-runs");
  const heading = node("div", "section-head");
  heading.append(node("h2", "", "Workflow runs"), workspaceLink("View activity", "activity", "text-link"));
  const list = node("div", "list");
  panel.append(heading, list);
  content.append(modules, panel);
  await showRunData(list, runs => {
    renderRunList(list, runs.slice(0, 3), "No workflow runs yet.");
  });
}

async function showRunData(target, render) {
  const token = state.token;
  const current = () => target.isConnected && token === state.token;
  target.replaceChildren(node("p", "muted", "Loading workflow runs…"));
  try {
    const data = await api("/api/v1/automation/runs");
    if (!current()) return;
    let names = new Map();
    try {
      const workflows = await api("/api/v1/automation/workflows");
      names = new Map(workflows.items.map(workflow => [workflow.id, workflow.name]));
    } catch {
      // The run list stays usable when workflow names cannot be loaded.
    }
    if (current()) render(data.items.map(run => ({
      ...run, name: names.get(run.workflow_id) ?? "Workflow " + run.workflow_id
    })));
  } catch (error) {
    if (current()) target.replaceChildren(empty(error.message));
  }
}

function renderRunList(list, runs, emptyMessage) {
  list.replaceChildren(...runs.map(run => {
    const row = listCard(run.name, new Date(run.created_at).toLocaleString());
    row.append(node("span", "tag run-" + run.status, run.status.replaceAll("_", " ")));
    return row;
  }));
  if (!runs.length) list.append(empty(emptyMessage));
}

async function loadActivity() {
  const content = setContent("Activity");
  const search = node("input");
  search.type = "search";
  search.placeholder = "Search workflow activity";
  search.disabled = true;
  const list = node("div", "list");
  content.append(labeledField("Search activity", search), node("h2", "", "Recent workflow runs"), list);
  await showRunData(list, runs => {
    search.disabled = false;
    const filter = () => {
      const query = search.value.trim().toLowerCase();
      const matching = runs.filter(run => (run.name + " " + run.status.replaceAll("_", " ")).toLowerCase().includes(query));
      renderRunList(list, matching, query ? "No matching workflow runs." : "No workflow runs yet.");
    };
    search.addEventListener("input", filter);
    filter();
  });
}

function loadRaksha() {
  const content = setContent("Raksha");
  const header = node("div", "raksha-intro");
  const owl = node("img");
  owl.src = "/art/owl.webp";
  owl.alt = "";
  header.append(owl, node("p", "", "Review your organization's workflow runs."));
  const ask = node("button", "primary", "What needs review?");
  ask.type = "button";
  const summary = node("div", "raksha-summary");
  ask.addEventListener("click", async () => {
    ask.disabled = true;
    await showRunData(summary, runs => {
      const review = runs.filter(run => ["failed", "waiting_approval"].includes(run.status));
      const panel = node("section", "panel");
      panel.append(node("h2", "", "Workflow review"));
      const counts = node("ul", "review-counts");
      for (const [label, total] of [
        ["Completed", runs.filter(run => run.status === "succeeded").length],
        ["Running", runs.filter(run => run.status === "running").length],
        ["Needs review", review.length]
      ]) {
        const item = node("li");
        item.append(node("span", "", label), node("strong", "", total));
        counts.append(item);
      }
      panel.append(counts, workspaceLink("Review activity", "activity", "primary"));
      summary.replaceChildren(panel);
    });
    ask.disabled = false;
  });
  content.append(header, ask, summary);
}

async function loadOverview(siteCode = "") {
  const content = setContent("Central management dashboard");
  const token = state.token;
  const active = () => content.isConnected && state.token === token;
  const controls = node("form", "panel");
  const site = node("input");
  site.maxLength = 64; site.value = siteCode;
  site.placeholder = "All fabrication sites";
  const refresh = node("button", "primary", "Refresh dashboard"); refresh.type = "submit";
  controls.append(labeledField("Fabrication site filter (optional)", site), refresh);
  controls.addEventListener("submit", event => {
    event.preventDefault();
    loadOverview(site.value.trim().toUpperCase());
  });
  content.append(controls, node("div", "notice",
    "Development preview. Counts are from the current organization and permitted departments. Site filtering applies only to fabrication, materials and quality. Other counts cover the organization."));
  const results = node("div");
  content.append(results);
  results.append(empty("Loading operational counts…"));
  try {
    const query = siteCode ? "?site_code=" + encodeURIComponent(siteCode) : "";
    const data = await api("/api/v1/operations/dashboard" + query);
    if (!active()) return;
    results.replaceChildren();
    results.append(node("p", "muted", "Fetched " + new Date(data.generated_at).toLocaleString() +
      " · Fabrication scope: " + (data.fabrication_site_filter || "All sites")));
    const label = key => key.replaceAll("_", " ").replace(/^./, letter => letter.toUpperCase());
    for (const [group, values] of Object.entries(data.metrics)) {
      results.append(node("h2", "", label(group)));
      const grid = node("div", "grid");
      for (const [key, value] of Object.entries(values)) {
        if (typeof value === "number") {
          grid.append(card(label(key), String(value), "Record count"));
        } else {
          for (const [status, count] of Object.entries(value)) {
            grid.append(card(label(key) + " — " + label(status), String(count), "Record count"));
          }
        }
      }
      results.append(grid);
    }
    results.append(node("h2", "", "Department work queues"));
    const list = node("div", "list");
    for (const item of data.departments) {
      const status = Object.entries(item.work_items).map(([key, value]) => label(key) + ": " + value).join(" · ");
      list.append(listCard(item.department_id + " · " + item.name, status,
        "Departments", () => navigate("departments")));
    }
    results.append(list);
  } catch (error) {
    if (active()) results.replaceChildren(empty(error.message));
  }
}

async function loadLauncher() {
  const content = setContent("Workspace launcher");
  const token = state.token;
  content.append(empty("Loading available workspaces…"));
  try {
    const data = await api("/api/v1/tenants/me/launcher");
    if (!content.isConnected || state.token !== token) return;
    content.replaceChildren();
    content.append(node("div", "notice", "These workspaces are enabled for your organization. Access to individual operations still depends on your permissions."));
    if (!data.items.length) {
      content.append(empty("No available workspaces are enabled. Ask your organization administrator to review the workspace catalog."));
    } else {
      const list = node("div", "list");
      for (const item of data.items) {
        list.append(listCard(item.name, item.description, "Shared projects", () => navigate("projects")));
      }
      content.append(list);
    }
    const catalog = node("button", "secondary", "View workspace catalog");
    catalog.type = "button";
    catalog.addEventListener("click", () => navigate("modules"));
    content.append(catalog);
  } catch (error) {
    if (content.isConnected && state.token === token) content.replaceChildren(empty(error.message));
  }
}

async function loadDepartments() {
  const content = setContent("Departments");
  const token = state.token;
  content.append(empty("Loading department directory…"));
  try {
    const data = await api("/api/v1/tenants/me/departments");
    if (!content.isConnected || state.token !== token) return;
    content.replaceChildren();
    content.append(node("div", "notice", "Each department has a shared work queue for authorized users. Dedicated domain workflows remain under development."));
    const search = node("input");
    search.type = "search";
    search.placeholder = "Search by department or work type";
    const field = node("label", "field", "Find a department");
    field.append(search);
    const accessible = node("input");
    accessible.type = "checkbox";
    const accessFilter = node("label", "", " Show departments I can work in");
    accessFilter.prepend(accessible);
    const list = node("div", "list");
    const render = () => {
      list.replaceChildren();
      const query = search.value.trim().toLowerCase();
      for (const department of data.items) {
        const canRead = department.work_queue_access?.read;
        const kinds = (department.work_queue_kinds ?? []).map(kind => kind.replaceAll("_", " "));
        if (accessible.checked && !canRead) continue;
        if (![department.department_id, department.name, ...kinds].join(" ").toLowerCase().includes(query)) continue;
        const workspace = department.shared_workspace;
        const workspaceDetail = workspace
          ? workspace.name + " · " + (workspace.enabled ? "Shared workspace enabled" : workspace.status === "available" ? "Not enabled" : "Planned")
          : "No shared workspace mapped yet";
        const detail = [workspaceDetail, kinds.join(", ")].filter(Boolean).join(" · ");
        list.append(listCard(department.department_id + " · " + department.name, detail,
          canRead ? (department.fabrication_site_limited ? "Site operations" : "Work queue") : workspace?.enabled ? "Open launcher" : null,
          () => canRead ? loadDepartmentWork(department) : navigate("launcher")));
      }
      if (!list.childElementCount) list.append(empty("No matching departments."));
    };
    search.addEventListener("input", render);
    accessible.addEventListener("change", render);
    render();
    content.append(field, accessFilter, list);
  } catch (error) {
    if (content.isConnected && state.token === token) content.replaceChildren(empty(error.message));
  }
}

const BUSINESS_SCREENS = {
  D02: {title:"Employee register", endpoint:"employees", fields:[
    ["employee_code","Employee code","text"],["display_name","Display name","text"],["job_title","Job title","text"]
  ], summary:item => item.employee_code + " · " + item.job_title + " · " + item.status, label:item => item.display_name},
  D03: {title:"Expense register", endpoint:"expenses", fields:[
    ["reference","Expense reference","text"],["description","Description","text"],["amount_minor","Amount (paise)","number"]
  ], summary:item => item.reference + " · INR " + (item.amount_minor / 100).toFixed(2) + " · " + item.status, label:item => item.description},
  D04: {title:"Sales pipeline", endpoint:"leads", fields:[
    ["company_name","Company name","text"],["opportunity","Opportunity","text"]
  ], summary:item => item.company_name + " · " + item.stage, label:item => item.opportunity},
  D06: {title:"Inventory register", endpoint:"inventory", fields:[
    ["sku","SKU","text"],["name","Item name","text"]
  ], summary:item => item.sku + " · " + item.quantity + " units", label:item => item.name}
};

const PEOPLE_SCREENS = {
  D02: [
    {title:"Shift roster", endpoint:"shift-rosters", fields:[
      ["employee_id","Employee ID","text"],["work_date","Work date","date"],["site_code","Site code","text"],
      ["shift","Shift",["day","night"]],["planned_minutes","Planned minutes","number",1,1440]
    ], label:item=>item.employee_id, summary:item=>item.work_date+" · "+item.site_code+" · "+item.shift+" · "+item.planned_minutes+" min · v"+item.version},
    {title:"Attendance corrections", endpoint:"attendance-corrections", fields:[
      ["attendance_id","Approved attendance record ID","text"],["reference","Correction reference","text"],
      ["new_minutes","Corrected minutes","number",0,1440],["expected_version","Attendance version","number",1,2147483645],
      ["reason","Reason","text"]
    ], label:item=>item.reference, summary:item=>item.attendance_id+" · "+item.old_minutes+" → "+item.new_minutes+" min · "+item.status+" · "+item.reason},
    {title:"Leave requests", endpoint:"leave-requests", fields:[
      ["employee_id","Employee ID","text"],["start_date","Start date","date"],["end_date","End date","date"],
      ["category","Leave category",["annual","sick","unpaid","other"]]
    ], label:item=>item.employee_id, summary:item=>item.start_date+" – "+item.end_date+" · "+item.category+" · "+item.status},
    {title:"Attendance register", endpoint:"attendance", fields:[
      ["employee_id","Employee ID","text"],["work_date","Work date","date"],
      ["site_code","Site code","text"],["minutes_worked","Minutes worked","number",0,1440]
    ], label:item=>item.employee_id, summary:item=>item.work_date+" · "+item.site_code+" · "+item.minutes_worked+" min · "+item.status+" · v"+item.version}
  ],
  D03: [
    {title:"Payroll drafts", endpoint:"payroll-drafts", fields:[
      ["employee_id","Employee ID","text"],["period_start","Period start (first day of month)","date"],
      ["gross_minor","Gross pay (paise)","number",0],["deductions_minor","Deductions (paise)","number",0]
    ], label:item=>item.employee_id, summary:item=>item.period_start+" · Draft net INR "+((item.gross_minor-item.deductions_minor)/100).toFixed(2)+" · "+item.status}
  ],
  D05: [
    {title:"Purchase requests", endpoint:"purchase-requests", fields:[
      ["reference","Purchase reference","text"],["inventory_id","Inventory record ID","text"],
      ["supplier_name","Supplier name","text"],["quantity","Quantity","number",1,1000000],
      ["unit_cost_minor","Unit cost (paise)","number",0]
    ], label:item=>item.reference, summary:item=>item.supplier_name+" · "+item.quantity+" units · "+item.status}
  ]
};

const ERP_SCREENS = {
  D17: [
    {title:"Fabrication work orders", group:"fabrication", endpoint:"work-orders", fields:[
      ["reference","Work order reference","text"],["site_code","Site code","text"],
      ["title","Work description","text"],["planned_date","Planned date","date"],
      ["target_quantity","Planned pieces","number",1,1000000]
    ], label:item=>item.reference+" · "+item.title, summary:item=>item.site_code+" · "+item.planned_date+" · "+item.status+" · "+item.completed_quantity+" / "+item.target_quantity+" pieces · v"+item.version}
  ],
  D06: [
    {title:"Barcode and QR identifiers", group:"warehouse", endpoint:"identifiers", fields:[
      ["inventory_id","Inventory record ID","text"],["kind","Identifier type",["barcode","qr"]],["value","Identifier value","text"]
    ], label:item=>item.value, summary:item=>item.kind+" · "+item.inventory_id},
    {title:"Warehouse balances", group:"warehouse", endpoint:"balances", fields:[], readOnly:true, label:item=>item.inventory_id, summary:item=>"Location "+item.location_id+" · "+item.quantity+" units"},
    {title:"Warehouse movements", group:"warehouse", endpoint:"movements", fields:[
      ["reference","Unique movement reference","text"],["inventory_id","Inventory record ID","text"],
      ["source_location_id","Source location ID (blank = unallocated)","text"],
      ["destination_location_id","Destination location ID (blank = unallocated)","text"],
      ["quantity","Quantity","number",1,1000000000],["expected_stock_version","Current inventory version","number",1,2147483646]
    ], label:item=>item.reference, summary:item=>item.inventory_id+" · "+(item.source_location_id||"Unallocated")+" → "+(item.destination_location_id||"Unallocated")+" · "+item.quantity+" units"},
    {title:"Warehouse locations", group:"warehouse", endpoint:"locations", fields:[
      ["code","Location code","text"],["name","Location name","text"]
    ], label:item=>item.name, summary:item=>item.code+" · "+(item.active?"Active":"Inactive")},
    {title:"SKU storage labels", group:"warehouse", endpoint:"placements", fields:[
      ["inventory_id","Inventory record ID","text"],["location_id","Warehouse location ID","text"]
    ], label:item=>item.inventory_id, summary:item=>"Location "+item.location_id+" · Label version "+item.version}
  ],
  D03: [
    {title:"Chart of accounts", group:"accounting", endpoint:"accounts", fields:[
      ["code","Account code","text"],["name","Account name","text"],
      ["kind","Account type",["asset","liability","equity","income","expense"]]
    ], label:item=>item.name, summary:item=>item.code+" · "+item.kind},
    {title:"Journal register", group:"accounting", endpoint:"journals", fields:[
      ["reference","Journal reference","text"],["entry_date","Entry date","date"],["memo","Memo","text"],
      ["lines","Journal lines (JSON array)","json",null,null,'[{"account_id":"","debit_minor":100},{"account_id":"","credit_minor":100}]']
    ], label:item=>item.reference, summary:item=>item.entry_date+" · "+item.status+" · "+item.total_minor+" paise"},
    {title:"Invoice drafts", group:"accounting", endpoint:"invoice-drafts", fields:[
      ["reference","Invoice reference","text"],["customer_id","Customer ID","text"],["invoice_date","Invoice date","date"],
      ["lines","Invoice lines (JSON array; tax in basis points)","json",null,null,'[{"description":"Item","quantity":1,"unit_price_minor":100,"tax_bps":0}]']
    ], label:item=>item.reference, summary:item=>item.invoice_date+" · Draft total "+item.total_minor+" paise"}
  ],
  D04: [
    {title:"Sales orders", group:"erp", endpoint:"sales-orders", fields:[
      ["reference","Order reference","text"],["customer_id","Customer ID","text"],["order_date","Order date","date"],
      ["lines","Order lines (JSON array)","json",null,null,'[{"inventory_id":"","quantity":1,"unit_price_minor":100}]']
    ], label:item=>item.reference, summary:item=>item.order_date+" · "+item.status+" · "+item.total_minor+" paise"}
  ]
};

async function loadTrialBalance() {
  const content = setContent("Trial balance");
  const token = state.token;
  const active = () => content.isConnected && state.token === token;
  const back = node("button","secondary","All departments");
  back.type = "button";
  back.addEventListener("click",()=>navigate("departments"));
  const form = node("form","panel");
  const through = node("input"); through.type = "date"; through.required = true;
  const submit = node("button","primary","Calculate trial balance"); submit.type = "submit";
  const results = node("div","list");
  form.append(labeledField("Through date",through),submit);
  content.append(back,form,results);
  form.addEventListener("submit",async event=>{
    event.preventDefault(); submit.disabled = true;
    results.replaceChildren();
    try {
      const data = await api("/api/v1/accounting/trial-balance?through="+encodeURIComponent(through.value));
      if (!active()) return;
      results.append(node("p","notice", "Debit "+data.total_debit_minor+" paise · Credit "+data.total_credit_minor+" paise · "+(data.balanced?"Balanced":"Unbalanced")));
      for (const item of data.items) {
        results.append(listCard(item.account_id,"Debit "+item.debit_minor+" · Credit "+item.credit_minor+" · Net debit "+item.net_debit_minor+" paise"));
      }
    } catch(err) {if(active()) results.append(empty(err.message));}
    finally {submit.disabled = false;}
  });
}




async function loadFabricationQuality(department,orderPath,offset=0) {
  const content=setContent("Fabrication quality");
  const token=state.token;
  const active=()=>content.isConnected && state.token===token;
  const back=node("button","secondary","Back to work orders"); back.type="button";
  back.addEventListener("click",()=>loadBusinessScreen(department,0,ERP_SCREENS.D17[0]));
  content.append(back);
  const path=orderPath+"/quality";
  async function mutate(button,url,body) {
    button.disabled=true;
    try {
      await api(url,{method:"POST",body:JSON.stringify(body)});
      if(active()) await loadFabricationQuality(department,orderPath,0);
    } catch(err) {if(active()) alert(err.message);}
    finally {button.disabled=false;}
  }
  try {
    const data=await api(path+"?offset="+offset);
    if(!active()) return;
    const order=data.order;
    content.append(listCard(order.reference,order.status+" · "+data.quality_status.replaceAll("_"," ")));
    if(data.access.manage && order.status==="completed" &&
       ["not_inspected","reinspection_required"].includes(data.quality_status)) {
      const form=node("form","panel");
      const ref=node("input"); ref.required=true; ref.maxLength=48;
      const defects=node("input"); defects.type="number"; defects.required=true;
      defects.min="0"; defects.max=String(order.completed_quantity); defects.step="1";
      const findings=node("textarea"); findings.required=true; findings.maxLength=4000;
      const correction=node("textarea"); correction.maxLength=4000;
      correction.required=data.quality_status==="reinspection_required";
      const submit=node("button","primary","Submit inspection"); submit.type="submit";
      form.append(node("p","muted","Inspect all "+order.completed_quantity+" completed pieces."),
        labeledField("Inspection reference",ref),labeledField("Defective pieces",defects),
        labeledField("Findings",findings),labeledField("Corrective action",correction),submit);
      form.addEventListener("submit",event=>{
        event.preventDefault();
        mutate(submit,path,{reference:ref.value.trim(),checked_quantity:order.completed_quantity,
          defect_quantity:Number(defects.value),findings:findings.value.trim(),
          corrective_action:correction.value.trim(),expected_version:order.version});
      });
      content.append(form);
    }
    for(const row of data.items) {
      const card=listCard(row.reference+" · Attempt "+row.attempt,
        row.status+" · "+row.result+" · "+row.defect_quantity+" defects / "+row.checked_quantity+" checked");
      card.append(node("p","muted",row.findings));
      if(row.corrective_action) card.append(node("p","muted","Corrective action: "+row.corrective_action));
      if(row.decision_note) card.append(node("p","muted","Review: "+row.decision_note));
      if(data.access.approve && row.status==="submitted") {
        const form=node("form");
        const decision=selectField(["accepted","rejected"]);
        const note=node("textarea"); note.required=true; note.maxLength=2000;
        const submit=node("button","secondary","Review findings"); submit.type="submit";
        form.append(labeledField("Accept or reject findings (not product release)",decision),
          labeledField("Review note",note),submit);
        form.addEventListener("submit",event=>{
          event.preventDefault();
          mutate(submit,path+"/"+encodeURIComponent(row.id)+"/decision",{
            decision:decision.value,note:note.value.trim(),expected_version:order.version});
        });
        card.append(form);
      }
      content.append(card);
    }
    if(!data.items.length) content.append(empty("No inspections recorded."));
    appendPager(content,offset,data.next_offset,next=>loadFabricationQuality(department,orderPath,next));
  } catch(err) {if(active()) content.append(empty(err.message));}
}

async function loadFabricationMaterials(department,orderPath,offset=0) {
  const content=setContent("Fabrication materials");
  const token=state.token;
  const active=()=>content.isConnected && state.token===token;
  const back=node("button","secondary","Back to work orders"); back.type="button";
  back.addEventListener("click",()=>loadBusinessScreen(department,0,ERP_SCREENS.D17[0]));
  content.append(back);
  const path=orderPath+"/materials";
  try {
    const data=await api(path+"?offset="+offset);
    if(!active()) return;
    const order=data.order;
    content.append(listCard(order.reference,order.status+" · order version "+order.version));
    content.append(node("p","muted","Issues use unallocated, unreserved stock. Returns restore stock to the unallocated pool. Use current inventory versions."));
    for(const kind of ["issue","return"]) {
      if(!data.can_manage || (kind==="issue" && order.status!=="in_progress") ||
         (kind==="return" && !["in_progress","completed"].includes(order.status))) continue;
      const form=node("form","panel");
      const reference=node("input"); reference.required=true; reference.maxLength=48;
      const record=node("input"); record.required=true; record.maxLength=36;
      const quantity=node("input"); quantity.type="number"; quantity.required=true; quantity.min="1"; quantity.max="1000000"; quantity.step="1";
      const version=node("input"); version.type="number"; version.required=true; version.min="1"; version.max="2147483646"; version.step="1";
      const button=node("button","primary",kind==="issue"?"Issue material":"Return unused material"); button.type="submit";
      form.append(labeledField("Unique transfer reference",reference),
        labeledField(kind==="issue"?"Inventory ID":"Original issue ID",record),
        labeledField("Quantity",quantity),labeledField("Current inventory version",version),button);
      form.addEventListener("submit",async event=>{
        event.preventDefault(); button.disabled=true;
        const body={reference:reference.value.trim(),quantity:Number(quantity.value),
          expected_version:order.version,expected_stock_version:Number(version.value)};
        body[kind==="issue"?"inventory_id":"issue_id"]=record.value.trim();
        try {
          await api(path+"/"+kind,{method:"POST",body:JSON.stringify(body)});
          if(active()) await loadFabricationMaterials(department,orderPath,0);
        } catch(err) {if(active()) alert(err.message);}
        finally {button.disabled=false;}
      });
      content.append(form);
    }
    for(const item of data.items) {
      const row=listCard(item.reference,item.kind+" · "+item.quantity+" units · stock v"+item.stock_version);
      row.append(node("p","muted","Inventory: "+item.inventory_id));
      row.append(node("p","muted",item.kind==="issue"?"Issue ID: "+item.id:"Original issue: "+item.issue_id));
      content.append(row);
    }
    if(!data.items.length) content.append(empty("No material movements recorded."));
    appendPager(content,offset,data.next_offset,next=>loadFabricationMaterials(department,orderPath,next));
  } catch(err) {if(active()) content.append(empty(err.message));}
}

async function loadFabricationCards(department, orderPath, offset=0) {
  const content = setContent("Fabrication job cards");
  const token = state.token;
  const active = () => content.isConnected && state.token === token;
  const back = node("button","secondary","Back to work orders"); back.type="button";
  back.addEventListener("click",()=>loadBusinessScreen(department,0,ERP_SCREENS.D17[0]));
  content.append(back);
  const path=orderPath+"/job-cards";
  async function mutate(button,url,body) {
    button.disabled=true;
    try {
      await api(url,{method:"POST",body:JSON.stringify(body)});
      if(active()) await loadFabricationCards(department,orderPath,offset);
    } catch(err) {if(active()) alert(err.message);}
    finally {button.disabled=false;}
  }
  try {
    const data=await api(path+"?offset="+offset);
    if(!active()) return;
    const order=data.order;
    content.append(listCard(order.reference,order.status+" · "+order.completed_quantity+" / "+order.target_quantity+" pieces"));
    if(data.access.manage && ["approved","in_progress"].includes(order.status)) {
      const form=node("form","panel");
      const fields=new Map();
      for(const [key,label] of [["reference","Job card reference"],["operation","Operation"],["team_code","Team code"]]) {
        const input=node("input"); input.required=true; input.maxLength=key==="operation"?160:48;
        fields.set(key,input); form.append(labeledField(label,input));
      }
      const quantity=node("input"); quantity.type="number"; quantity.required=true;
      quantity.min="1"; quantity.max=String(order.target_quantity); quantity.step="1";
      const submit=node("button","primary","Allocate job card"); submit.type="submit";
      form.append(labeledField("Allocated pieces",quantity),submit);
      form.addEventListener("submit",async event=>{
        event.preventDefault();
        const body=Object.fromEntries(Array.from(fields,([key,input])=>[key,input.value.trim()]));
        await mutate(submit,path,{...body,target_quantity:Number(quantity.value),expected_version:order.version});
      });
      content.append(form);
    }
    for(const card of data.items) {
      const row=listCard(card.reference+" · "+card.operation,card.team_code+" · "+card.status+" · "+card.completed_quantity+" / "+card.target_quantity+" pieces");
      if(data.access.manage && order.status==="in_progress") {
        const base={expected_version:order.version,expected_card_version:card.version};
        const cardPath=path+"/"+encodeURIComponent(card.id);
        if(card.status==="planned") {
          const start=node("button","secondary","Start job"); start.type="button";
          start.addEventListener("click",()=>mutate(start,cardPath+"/start",base)); row.append(start);
        }
        if(card.status==="in_progress") {
          const form=node("form");
          const quantity=node("input"); quantity.type="number"; quantity.required=true;
          quantity.min="1"; quantity.max=String(card.target_quantity-card.completed_quantity); quantity.step="1";
          const submit=node("button","secondary","Record pieces"); submit.type="submit";
          form.append(labeledField("Newly completed pieces",quantity),submit);
          form.addEventListener("submit",event=>{
            event.preventDefault();
            mutate(submit,cardPath+"/progress",{...base,quantity:Number(quantity.value)});
          });
          row.append(form);
        }
      }
      content.append(row);
    }
    if(!data.items.length) content.append(empty("No job cards allocated."));
    appendPager(content,offset,data.next_offset,next=>loadFabricationCards(department,orderPath,next));
  } catch(err) {if(active()) content.append(empty(err.message));}
}

async function loadBusinessScreen(department, offset = 0, screen = BUSINESS_SCREENS[department.department_id]) {
  if (!screen) return;
  const content = setContent(screen.title);
  const token = state.token;
  const active = () => content.isConnected && state.token === token;
  const path = "/api/v1/" + (screen.group || "business") + "/" + screen.endpoint;
  let access = department.work_queue_access || {};
  const back = node("button", "secondary", "All departments");
  back.type = "button";
  back.addEventListener("click", () => navigate("departments"));
  content.append(back, node("div", "notice", "Development preview. Use synthetic records only until the access and data handling controls are reviewed."));
  async function mutate(button, url, method, payload) {
    button.disabled = true;
    try {
      await api(url, {method, body:JSON.stringify(payload)});
      if (active()) await loadBusinessScreen(department, offset, screen);
    } catch (err) { if (active()) alert(err.message); }
    finally { button.disabled = false; }
  }
  try {
    const data = await api(path + "?offset=" + offset);
    if (!active()) return;
    access = data.access || access;
    if (access.manage && !screen.readOnly) {
      const form = node("form", "panel");
      const inputs = new Map();
      for (const [key, label, type, min, max, example] of screen.fields) {
        const input = type === "json" ? node("textarea") : Array.isArray(type) ? selectField(type) : node("input");
        if (!Array.isArray(type) && type !== "json") input.type = type;
        if (type === "json") { input.value = example || "[]"; input.rows = 6; }
        input.required = !["source_location_id","destination_location_id"].includes(key);
        input.maxLength = type === "json" ? 50000 : ["description","memo"].includes(key) ? 240 : 160;
        if (["employee_code","sku","reference","site_code","code"].includes(key)) {
          input.maxLength = 48;
          input.pattern = "[A-Z0-9][A-Z0-9_\\-]{0,47}";
        }
        if (key === "job_title") input.maxLength = 120;
        if (["employee_id","attendance_id","inventory_id","customer_id","location_id","source_location_id","destination_location_id"].includes(key)) input.maxLength = 36;
        if (type === "number") {
          input.step = "1";
          input.min = String(min ?? 1);
          input.max = String(max ?? 1000000000000);
        }
        inputs.set(key, input);
        form.append(labeledField(label, input));
      }
      const submit = node("button", "primary", "Create record");
      submit.type = "submit";
      form.append(submit);
      form.addEventListener("submit", async event => {
        event.preventDefault();
        const values = {};
        try {
          for (const [key,input] of inputs) {
            values[key] = input.tagName === "TEXTAREA" ? JSON.parse(input.value) : input.type === "number" ? Number(input.value) : input.value.trim();
            if (["source_location_id","destination_location_id"].includes(key) && values[key] === "") values[key] = null;
          }
          await mutate(submit, path, "POST", values);
        } catch(err) { if(active()) alert("Invalid JSON: "+err.message); }
      });
      content.append(form);
    }
    const list = node("div","list");
    for (const item of data.items) {
      const row = listCard(screen.label(item),screen.summary(item));
      if (["employees","attendance","inventory","accounts","locations"].includes(screen.endpoint)) row.append(node("p","muted","Record ID: "+item.id));
      const actions = node("div","actions");
      const itemPath = path + "/" + encodeURIComponent(item.id);
      function action(label, suffix, method, values) {
        const button = node("button","secondary",label);
        button.type = "button";
        button.addEventListener("click",() => mutate(button,itemPath + suffix,method,values));
        actions.append(button);
      }
      if (screen.endpoint === "work-orders") {
        const cards = node("button","secondary","Job cards"); cards.type="button";
        cards.addEventListener("click",()=>loadFabricationCards(department,itemPath));
        actions.append(cards);
        const materials=node("button","secondary","Materials"); materials.type="button";
        materials.addEventListener("click",()=>loadFabricationMaterials(department,itemPath));
        actions.append(materials);
        const quality=node("button","secondary","Quality inspection"); quality.type="button";
        quality.addEventListener("click",()=>loadFabricationQuality(department,itemPath));
        actions.append(quality);
        if (access.approve && item.status === "submitted") {
          for (const decision of ["approved","rejected"]) {
            action(decision,"/decision","POST",{decision,expected_version:item.version});
          }
        }
        if (access.manage && item.status === "approved") {
          action("Start work","/start","POST",{expected_version:item.version});
        }
        if (access.manage && item.status === "in_progress") {
          const form = node("form");
          const quantity = node("input");
          quantity.type="number"; quantity.required=true; quantity.step="1";
          quantity.min="1"; quantity.max=String(item.target_quantity-item.completed_quantity);
          const button=node("button","secondary","Record progress"); button.type="submit";
          form.append(labeledField("Newly completed pieces",quantity),button);
          form.addEventListener("submit",async event=>{
            event.preventDefault();
            await mutate(button,itemPath+"/progress","POST",{quantity:Number(quantity.value),expected_version:item.version});
          });
          actions.append(form);
        }
      }
      if (screen.endpoint === "shift-rosters" && access.manage) {
        const form=node("form");
        const site=node("input"); site.required=true; site.maxLength=48; site.value=item.site_code;
        const shift=selectField(["day","night"]); shift.value=item.shift;
        const minutes=node("input"); minutes.type="number"; minutes.required=true; minutes.min="1"; minutes.max="1440"; minutes.step="1"; minutes.value=String(item.planned_minutes);
        const button=node("button","secondary","Update roster"); button.type="submit";
        form.append(labeledField("Site code",site),labeledField("Shift",shift),labeledField("Planned minutes",minutes),button);
        form.addEventListener("submit",event=>{
          event.preventDefault();
          mutate(button,itemPath,"PATCH",{site_code:site.value.trim(),shift:shift.value,planned_minutes:Number(minutes.value),expected_version:item.version});
        });
        actions.append(form);
      }
      if (screen.endpoint === "attendance-corrections" && access.approve && item.status === "submitted") {
        const form=node("form");
        const decision=selectField(["approved","rejected"]);
        const note=node("textarea"); note.required=true; note.minLength=2; note.maxLength=2000;
        const button=node("button","secondary","Review correction"); button.type="submit";
        form.append(labeledField("Decision",decision),labeledField("Review note",note),button);
        form.addEventListener("submit",event=>{
          event.preventDefault();
          mutate(button,itemPath+"/decision","POST",{decision:decision.value,note:note.value.trim()});
        });
        actions.append(form);
      }
      if (screen.endpoint === "employees" && access.manage) {
        const next = item.status === "active" ? "inactive" : "active";
        action(next,"/status","PATCH",{status:next});
      }
      if (screen.endpoint === "leads" && access.manage) {
        const targets = {new:["qualified","lost"],qualified:["won","lost"]};
        for (const stage of targets[item.stage] || []) {
          action(stage,"/stage","PATCH",{expected_stage:item.stage,stage});
        }
      }
      if (["expenses","leave-requests","attendance","payroll-drafts","purchase-requests","sales-orders"].includes(screen.endpoint) && access.approve && item.status === "submitted") {
        for (const decision of ["approved","rejected"]) {
          action(decision,"/decision","POST",{decision});
        }
      }
      if (screen.endpoint === "inventory") {
        const check = node("button","secondary","Check warehouse balance"); check.type = "button";
        const result = node("p","muted");
        check.addEventListener("click",async()=>{
          check.disabled = true;
          try {
            const data = await api("/api/v1/warehouse/reconciliation/"+encodeURIComponent(item.id));
            if(active()) result.textContent = "Total "+data.total_quantity+" · Allocated "+data.allocated_quantity+" · Unallocated "+data.unallocated_quantity+" · Reserved "+data.reserved_quantity+" · Available "+data.available_quantity+" · Version "+data.stock_version+" · "+(data.consistent?"Consistent":"Review required");
          } catch(err) { if(active()) result.textContent=err.message; }
          finally { check.disabled=false; }
        });
        actions.append(check,result);
      }
      if (screen.endpoint === "inventory" && access.manage) {
        const form = node("form");
        const delta = node("input"); delta.type = "number"; delta.step = "1"; delta.required = true;
        delta.min = "-1000000000"; delta.max = "1000000000";
        const reason = node("input"); reason.required = true; reason.maxLength = 240;
        const submit = node("button","secondary","Adjust stock"); submit.type = "submit";
        form.append(labeledField("Quantity change (+/-)",delta),labeledField("Reason",reason),submit);
        form.addEventListener("submit",async event => {
          event.preventDefault();
          await mutate(submit,itemPath + "/adjustments","POST",{
            delta:Number(delta.value),expected_version:item.version,reason:reason.value
          });
        });
        actions.append(form);
      }
      if (screen.endpoint === "purchase-requests" && item.status === "approved" && access.receive) {
        const form = node("form");
        const version = node("input"); version.type = "number"; version.required = true;
        version.min = "1"; version.max = "2147483646"; version.step = "1";
        const receive = node("button","secondary","Receive full quantity"); receive.type = "submit";
        form.append(labeledField("Current stock version",version),receive);
        form.addEventListener("submit",async event=>{
          event.preventDefault();
          await mutate(receive,itemPath+"/receive","POST",{expected_stock_version:Number(version.value)});
        });
        actions.append(form);
      }
      if (screen.endpoint === "journals" && access.approve && item.status === "draft") {
        action("Post journal","/post","POST",{});
      }
      if (screen.endpoint === "sales-orders" && item.status === "approved") {
        const inspect = node("button","secondary","Reservation status"); inspect.type="button";
        const result = node("p","muted");
        inspect.addEventListener("click",async()=>{
          inspect.disabled=true;
          try {
            const data=await api(itemPath+"/reservations");
            if(active()) result.textContent=data.items.length ? data.items.map(line=>line.inventory_id+" · "+line.quantity+" · "+line.status).join("; ") : "No reservation";
          } catch(err) { if(active()) result.textContent=err.message; }
          finally { inspect.disabled=false; }
        });
        actions.append(inspect,result);
      }
      if (screen.endpoint === "sales-orders" && access.dispatch && item.status === "approved") {
        const form = node("form");
        const versions = node("textarea"); versions.required = true; versions.maxLength = 12000;
        versions.value = JSON.stringify(Object.fromEntries(item.lines.map(line=>[line.inventory_id,null])),null,2);
        const button = node("button","secondary","Dispatch full order"); button.type = "submit";
        const operation=selectField(["reserve","release-reservation","dispatch"]);
        operation.value="dispatch";
        button.textContent="Execute stock operation";
        form.append(labeledField("Operation",operation),labeledField("Current stock versions (JSON)",versions),button);
        form.addEventListener("submit",async event=>{
          event.preventDefault();
          try { await mutate(button,itemPath+"/"+operation.value,"POST",{expected_versions:JSON.parse(versions.value)}); }
          catch(err) {if(active()) alert(err.message);}
        });
        actions.append(form);
      }
      if (screen.endpoint === "placements" && access.manage) {
        const form = node("form");
        const destination = node("input"); destination.required = true; destination.maxLength = 36;
        const submit = node("button","secondary","Update storage label"); submit.type = "submit";
        form.append(labeledField("New warehouse location ID",destination),submit);
        form.addEventListener("submit",async event=>{
          event.preventDefault();
          await mutate(submit,itemPath,"PATCH",{location_id:destination.value.trim(),expected_version:item.version});
        });
        actions.append(form);
      }
      if (actions.childElementCount) row.append(actions);
      list.append(row);
    }
    content.append(data.items.length ? list : empty("No records yet."));
    appendPager(content,offset,data.next_offset,next => loadBusinessScreen(department,next,screen));
  } catch (err) { if (active()) content.append(empty(err.message)); }
}

async function loadSiteAttendance() {
  const content = setContent("Site attendance");
  const token = state.token;
  const epoch = (window.__siteAttendanceEpoch || 0) + 1;
  window.__siteAttendanceEpoch = epoch;
  const active = () => content.isConnected && state.token === token && window.__siteAttendanceEpoch === epoch;
  let sites = [];
  let busy = false;
  const status = node("p","muted");
  status.setAttribute("role","status");
  const notice = node("div","notice","Worker drafts are encrypted in a separate vault on this device. Use HTTPS and a separate passphrase. Open an assigned site while online. You can then save drafts offline and sync them when reconnected.");
  const unlockForm = node("form","panel");
  const passphrase = node("input"); passphrase.type="password"; passphrase.required=true;
  passphrase.minLength=16; passphrase.maxLength=256; passphrase.autocomplete="off";
  const unlock = node("button","primary","Unlock worker vault"); unlock.type="submit";
  unlockForm.append(labeledField("Separate vault passphrase (16–256 characters)",passphrase),unlock);
  const lock = node("button","secondary","Lock vault"); lock.type="button"; lock.disabled=true;
  const siteList = node("div","list");
  const pending = node("div","list");
  const refresh = node("button","secondary","Refresh sites"); refresh.type="button";
  content.append(notice,unlockForm,lock,refresh,status,node("h2","","My sites"),siteList,node("h2","","Encrypted pending drafts"),pending);

  function renderPending() {
    pending.replaceChildren();
    for (const entry of siteWorkerEntries) {
      const site = sites.find(item=>item.id===entry.body.site_id);
      const row = listCard(site?.name || "Assigned site",entry.body.work_date+" · "+entry.body.minutes_worked+" minutes");
      const sync = node("button","secondary","Sync"); sync.type="button"; sync.disabled=busy || !navigator.onLine;
      sync.addEventListener("click",async()=>{
        if(!active() || busy || !siteWorkerVault) return;
        busy=true; renderPending();
        try {
          const {site_id,...body}=entry.body;
          await api("/api/v1/sites/"+encodeURIComponent(site_id)+"/attendance/sync",{method:"POST",body:JSON.stringify(body)});
          const next=siteWorkerEntries.filter(item=>item.body.event_id!==body.event_id);
          await siteWorkerVault.save(next); siteWorkerEntries=next;
          if(active()) status.textContent="Server receipt confirmed; encrypted draft removed.";
        }catch(err){if(active())status.textContent="Sync paused: "+err.message;}
        finally{busy=false;if(active())renderPending();}
      });
      const discard=node("button","secondary","Discard");discard.type="button";discard.disabled=busy;
      discard.addEventListener("click",async()=>{
        if(!active()||busy||!siteWorkerVault)return;busy=true;renderPending();
        try{const next=siteWorkerEntries.filter(item=>item.body.event_id!==entry.body.event_id);await siteWorkerVault.save(next);siteWorkerEntries=next;}
        catch(err){if(active())status.textContent=err.message;}
        finally{busy=false;if(active())renderPending();}
      });
      row.append(sync,discard);pending.append(row);
    }
    if(!siteWorkerEntries.length)pending.append(empty("No encrypted drafts."));
  }
  function renderSites() {
    siteList.replaceChildren();
    for(const site of sites) siteList.append(listCard(site.name,site.code+" · "+site.role,"Open attendance",()=>loadSiteRecords(site)));
    if(!sites.length)siteList.append(empty("No active site memberships. Refresh while online."));
  }
  async function refreshSites() {
    if(!active()||busy||!siteWorkerVault||!navigator.onLine)return;
    busy=true;refresh.disabled=true;
    try{const data=await api("/api/v1/sites/mine");if(!active())return;sites=data.items;renderSites();status.textContent="Site memberships refreshed.";}
    catch(err){if(active())status.textContent=err.message;}
    finally{busy=false;refresh.disabled=false;}
  }
  unlockForm.addEventListener("submit",async event=>{
    event.preventDefault();if(!active()||busy||siteWorkerVault)return;
    busy=true;unlock.disabled=true;
    try{
      const opened=await UOSAttendanceVault.open(state.user,passphrase.value,"worker");
      if(!active()){opened.lock();return;}
      siteWorkerVault=opened;siteWorkerEntries=opened.entries.slice();unlockForm.hidden=true;lock.disabled=false;
      renderPending();status.textContent="Worker vault unlocked.";
    }catch(err){if(active())status.textContent=err.message;}
    finally{passphrase.value="";busy=false;unlock.disabled=false;}
    if(active()&&siteWorkerVault&&navigator.onLine)await refreshSites();
  });
  lock.addEventListener("click",()=>{
    if(!active()||busy)return;siteWorkerVault?.lock();siteWorkerVault=null;siteWorkerEntries=[];sites=[];unlockForm.hidden=false;lock.disabled=true;renderPending();renderSites();status.textContent="Worker vault locked.";
  });
  refresh.addEventListener("click",refreshSites);
  if(!window.__siteAttendanceOnlineHandler){
    window.__siteAttendanceOnlineHandler=()=>{if(state.page==="sites")navigate("sites");};
    window.addEventListener("online",window.__siteAttendanceOnlineHandler);
  }
  unlockForm.hidden = Boolean(siteWorkerVault);
  lock.disabled = !siteWorkerVault;
  renderPending();renderSites();
  if (siteWorkerVault && navigator.onLine) await refreshSites();
}

async function loadSiteRecords(site, offset=0) {
  const content=setContent(site.name+" · Attendance");
  const token=state.token;
  const active=()=>content.isConnected&&state.token===token;
  const path="/api/v1/sites/"+encodeURIComponent(site.id)+"/attendance";
  const back=node("button","secondary","Back to sites");back.type="button";back.addEventListener("click",()=>navigate("sites"));content.append(back);
  if(site.role==="worker"){
    const form=node("form","panel");
    const date=node("input");date.type="date";date.required=true;
    const minutes=node("input");minutes.type="number";minutes.required=true;minutes.min="0";minutes.max="1440";minutes.step="1";
    const submit=node("button","primary","Save encrypted attendance draft");submit.type="submit";
    const message=node("p","muted");message.setAttribute("role","status");
    form.append(labeledField("Work date",date),labeledField("Minutes worked",minutes),submit,message);content.append(form);
    form.addEventListener("submit",async event=>{
      event.preventDefault();if(!active()||!form.reportValidity())return;
      if(!window.crypto?.randomUUID){message.textContent="Secure event IDs are unavailable in this browser.";return;}
      submit.disabled=true;
      try{
        const vault = siteWorkerVault;
        if (!vault) throw Error("Unlock the worker vault from the Site Attendance page first.");
        // site came from the authenticated membership list. The server rechecks
        // active membership and employee status before accepting any sync.
        const body={event_id:crypto.randomUUID(),site_id:site.id,work_date:date.value,minutes_worked:Number(minutes.value)};

        if(siteWorkerEntries.length>=100)throw Error("Encrypted worker queue is full.");
        if(siteWorkerEntries.some(entry=>entry.body.site_id===site.id&&entry.body.work_date===date.value))throw Error("This site already has a draft for that work date.");
        const next=[...siteWorkerEntries,{body,queuedAt:Date.now()}];
        await vault.save(next);
        if (!active() || siteWorkerVault !== vault) return;
        siteWorkerEntries=next;
        message.textContent="Attendance saved in the encrypted worker vault. Return to Site Attendance to sync.";
      }catch(err){if(active())message.textContent=err.message;}
      finally{submit.disabled=false;}
    });
  }
  try{
    const data=await api(path+"?offset="+offset);if(!active())return;
    const list=node("div","list");
    for(const item of data.items){
      const row=listCard(item.work_date,item.employee_id+" · "+item.minutes_worked+" min · "+item.status+" · Location: "+item.location_result);
      if(site.role==="supervisor"&&item.status==="submitted")for(const decision of ["approved","rejected"]){
        const button=node("button","secondary",decision);button.type="button";
        button.addEventListener("click",async()=>{button.disabled=true;try{await api(path+"/"+encodeURIComponent(item.id)+"/decision",{method:"POST",body:JSON.stringify({decision})});if(active())await loadSiteRecords(site,offset);}catch(err){if(active())alert(err.message);}finally{button.disabled=false;}});
        row.append(button);
      }
      list.append(row);
    }
    content.append(data.items.length?list:empty("No attendance records."));
    appendPager(content,offset,data.next_offset,next=>loadSiteRecords(site,next));
  }catch(err){if(active())content.append(empty(err.message));}
}

function labeledField(label, input) {
  const field = node("label", "field", label);
  field.append(input);
  return field;
}

function selectField(values) {
  const select = node("select");
  for (const value of values) {
    const option = node("option", "", value.replaceAll("_", " "));
    option.value = value;
    select.append(option);
  }
  return select;
}

async function loadDepartmentWork(department, offset = 0) {
  const content = setContent(department.department_id + " · " + department.name);
  const token = state.token;
  const active = () => content.isConnected && state.token === token;
  const path = "/api/v1/departments/" + encodeURIComponent(department.department_id) + "/work-items";
  if (department.department_id === "D17" && department.fabrication_site_limited) {
    content.append(node("p","notice","Only granted fabrication sites are visible. Tenant-wide work queues require separate access."));
    content.append(listCard("Work orders and job cards","Site-scoped fabrication records","Open",()=>loadBusinessScreen(department,0,ERP_SCREENS.D17[0])));
    content.append(listCard("Daily manpower reports","Site-scoped reporting","Open",()=>loadFabricationReports()));
    content.append(listCard("Department directory","","Back",()=>navigate("departments")));
    return;
  }
  try {
    const data = await api(path + "?offset=" + offset);
    if (!active()) return;
    content.append(node("div", "notice", "Shared work queue. Do not enter clinical records, payment details, credentials, or other sensitive personal data."));
    const back = node("button", "secondary", "All departments");
    back.type = "button";
    back.addEventListener("click", () => navigate("departments"));
    content.append(back);
    if (BUSINESS_SCREENS[department.department_id]) {
      const domain = node("button", "secondary", BUSINESS_SCREENS[department.department_id].title);
      domain.type = "button";
      domain.addEventListener("click", () => loadBusinessScreen(department));
      content.append(domain);
    }
    for (const screen of PEOPLE_SCREENS[department.department_id] || []) {
      const button = node("button","secondary",screen.title);
      button.type = "button";
      button.addEventListener("click",()=>loadBusinessScreen(department,0,screen));
      content.append(button);
    }
    for (const screen of ERP_SCREENS[department.department_id] || []) {
      const button = node("button","secondary",screen.title);
      button.type = "button";
      button.addEventListener("click",()=>loadBusinessScreen(department,0,screen));
      content.append(button);
    }
    if (department.department_id === "D03") {
      const button = node("button","secondary","Trial balance");
      button.type = "button";
      button.addEventListener("click",loadTrialBalance);
      content.append(button);
    }
    if (department.department_id === "D06") {
      const form=node("form","panel");
      const value=node("input"); value.required=true; value.maxLength=128; value.autocomplete="off";
      const button=node("button","secondary","Look up scanned identifier"); button.type="submit";
      const result=node("p","muted");
      form.append(labeledField("Barcode/QR text (or USB scanner)",value),button,result);
      form.addEventListener("submit",async event=>{
        event.preventDefault(); button.disabled=true;
        try {
          const data=await api("/api/v1/warehouse/identifier-lookup?value="+encodeURIComponent(value.value));
          if(active()) result.textContent=data.inventory.sku+" · "+data.inventory.name+" · "+data.inventory.quantity+" units · version "+data.inventory.version;
        } catch(err) {if(active()) result.textContent=err.message;}
        finally {button.disabled=false;}
      });
      content.append(form);
    }
    if (department.department_id === "D17") {
      const reports = node("button", "secondary", "Daily manpower reports");
      reports.type = "button";
      reports.addEventListener("click", () => loadFabricationReports());
      content.append(reports);
    }
    if (data.access.manage) {
      const form = node("form", "panel");
      const kind = selectField(data.kinds);
      const title = node("input"); title.required = true; title.maxLength = 160;
      const description = node("textarea"); description.maxLength = 4000;
      const reviewRequired = node("input"); reviewRequired.type = "checkbox";
      const submit = node("button", "primary", "Create work item"); submit.type = "submit";
      const error = node("p", "error"); error.setAttribute("role", "alert");
      form.append(labeledField("Category", kind), labeledField("Title", title),
        labeledField("Description", description), labeledField("Require a separate reviewer", reviewRequired), submit, error);
      form.addEventListener("submit", async event => {
        event.preventDefault(); submit.disabled = true; error.textContent = "";
        try {
          await api(path, {method:"POST", body:JSON.stringify({
            kind:kind.value, title:title.value, description:description.value, review_required:reviewRequired.checked
          })});
          if (active()) await loadDepartmentWork(department);
        } catch (err) { if (active()) error.textContent = err.message; }
        finally { submit.disabled = false; }
      });
      content.append(form);
    }
    const list = node("div", "list");
    const transitions = {open:["in_progress","cancelled"], in_progress:["completed","cancelled"]};
    for (const item of data.items) {
      const row = listCard(item.title, [item.kind.replaceAll("_", " "), item.status.replaceAll("_", " "),
        item.review_required ? "Review required" : "", item.description].filter(Boolean).join(" · "));
      const actions = node("div", "actions");
      const itemPath = path + "/" + encodeURIComponent(item.id);
      const addAction = (label, route, method, payload) => {
        const button = node("button", "secondary", label);
        button.type = "button";
        button.addEventListener("click", async () => {
          const buttons = [...actions.querySelectorAll("button")];
          buttons.forEach(action => { action.disabled = true; });
          try {
            await api(itemPath + route, {
              method, body:JSON.stringify({...payload, expected_version:item.version})
            });
            if (active()) await loadDepartmentWork(department, offset);
          } catch (err) { if (active()) alert(err.message); }
          finally { buttons.forEach(action => { action.disabled = false; }); }
        });
        actions.append(button);
      };
      if (data.access.manage) {
        const targets = item.status === "in_progress" && item.review_required
          ? ["in_review", "cancelled"] : transitions[item.status] || [];
        for (const target of targets) {
          const label = target === "in_review" ? "Submit for review" : target.replaceAll("_", " ");
          addAction(label, "/status", "PATCH", {status:target});
        }
      }
      if (item.can_review) {
        addAction("Approve", "/review", "POST", {decision:"approved"});
        addAction("Request changes", "/review", "POST", {decision:"changes_requested"});
      }
      if (actions.childElementCount) row.append(actions);
      list.append(row);
    }
    content.append(data.items.length ? list : empty("No work items."));
    appendPager(content, offset, data.next_offset, next => loadDepartmentWork(department, next));
  } catch (err) { if (active()) content.append(empty(err.message)); }
}

function appendPager(content, offset, nextOffset, reload) {
  const actions = node("div", "actions");
  for (const [label, next] of [["Previous", offset > 0 ? Math.max(0, offset - 50) : null],
                              ["Next", nextOffset]]) {
    if (next === null) continue;
    const button = node("button", "secondary", label);
    button.type = "button";
    button.addEventListener("click", () => reload(next));
    actions.append(button);
  }
  content.append(actions);
}

async function loadFabricationReports(offset = 0) {
  const content = setContent("Fabrication · Daily manpower");
  const token = state.token;
  const active = () => content.isConnected && state.token === token;
  const path = "/api/v1/fabrication/daily-reports";
  try {
    const data = await api(path + "?offset=" + offset);
    if (!active()) return;
    content.append(node("div", "notice", "Aggregate manpower reporting only. Do not include worker names, photographs, location coordinates or identity documents."));
    const back = node("button", "secondary", "All departments");
    back.type = "button";
    back.addEventListener("click", () => navigate("departments"));
    content.append(back);
    if (data.access.manage) {
      const form = node("form", "panel");
      const site = node("input"); site.required = true; site.maxLength = 64; site.pattern = "[A-Za-z0-9][A-Za-z0-9_\\-]{0,63}";
      const date = node("input"); date.type = "date"; date.required = true;
      const shift = selectField(["day","night"]);
      const manpower = node("input"); manpower.type = "number"; manpower.min = "0"; manpower.max = "10000"; manpower.step = "1"; manpower.required = true;
      const summary = node("textarea"); summary.maxLength = 4000;
      const submit = node("button", "primary", "Submit daily report"); submit.type = "submit";
      const error = node("p", "error"); error.setAttribute("role", "alert");
      form.append(labeledField("Site code", site), labeledField("Work date", date),
        labeledField("Shift", shift), labeledField("Manpower count", manpower),
        labeledField("Work summary", summary), submit, error);
      form.addEventListener("submit", async event => {
        event.preventDefault(); submit.disabled = true; error.textContent = "";
        try {
          await api(path, {method:"POST", body:JSON.stringify({site_code:site.value, work_date:date.value,
            shift:shift.value, manpower:Number(manpower.value), work_summary:summary.value})});
          if (active()) await loadFabricationReports();
        } catch (err) { if (active()) error.textContent = err.message; }
        finally { submit.disabled = false; }
      });
      content.append(form);
    }
    const list = node("div", "list");
    for (const item of data.items) {
      const row = listCard(item.site_code + " · " + item.work_date,
        item.shift + " · " + item.manpower + " workers · " + item.status + " · " + item.work_summary);
      if (item.decision_note) row.append(node("p", "", item.decision_note));
      if (data.access.approve && item.status === "submitted" && state.user?.id !== item.submitted_by) {
        const actions = node("div", "actions");
        const note = node("textarea"); note.maxLength = 2000;
        actions.append(labeledField("Decision note", note));
        for (const decision of ["approved","rejected"]) {
          const button = node("button", "secondary", decision);
          button.type = "button";
          button.addEventListener("click", async () => {
            button.disabled = true;
            try {
              await api(path + "/" + encodeURIComponent(item.id) + "/decision", {
                method:"POST", body:JSON.stringify({decision, note:note.value})
              });
              if (active()) await loadFabricationReports(offset);
            } catch (err) { if (active()) alert(err.message); }
            finally { button.disabled = false; }
          });
          actions.append(button);
        }
        row.append(actions);
      }
      list.append(row);
    }
    content.append(data.items.length ? list : empty("No daily reports."));
    appendPager(content, offset, data.next_offset, loadFabricationReports);
  } catch (err) { if (active()) content.append(empty(err.message)); }
}

async function loadModules() {
  const content = setContent("Workspaces");
  try {
    const data = await api("/api/v1/tenants/me/modules");
    const list = node("div", "list");
    for (const item of data.items) {
      const enabled = item.enabled ? "Enabled" : item.status === "available" ? "Available" : "Planned";
      list.append(listCard(item.name, `${item.category} · ${enabled} · ${item.description}`, item.status === "available" ? (item.enabled ? "Disable" : "Enable") : "", async () => {
        try {
          await api(`/api/v1/tenants/me/modules/${encodeURIComponent(item.module_id)}`, {method:"PUT", body:JSON.stringify({enabled:!item.enabled, configuration:item.configuration || {}})});
          loadModules();
        } catch (error) { alert(error.message); }
      }));
    }
    content.append(list);
  } catch (error) { content.append(empty(error.message)); }
}
async function loadProjects() {
  const content = setContent("Projects");
  const panel = node("section", "panel");
  panel.append(node("h2", "", "Create project"));
  const form = node("form");
  const name = node("input"); name.required = true; name.maxLength = 160; name.placeholder = "Project name";
  const description = node("textarea"); description.placeholder = "Description";
  const nameField = node("label","field","Name"); nameField.append(name);
  const descriptionField = node("label","field","Description"); descriptionField.append(description);
  const submit = node("button","primary","Create project"); submit.type = "submit";
  form.append(nameField,descriptionField,submit);
  form.addEventListener("submit",async(event)=>{event.preventDefault();try{await api("/api/v1/workspace/projects",{method:"POST",body:JSON.stringify({name:name.value,description:description.value})});loadProjects();}catch(error){alert(error.message);}});
  panel.append(form); content.append(panel);
  try {
    const data = await api("/api/v1/workspace/projects");
    const list = node("div","list"); list.style.marginTop="16px";
    for(const project of data.items){
      list.append(listCard(project.name,`${project.status} · ${project.description}`,"Tasks",()=>loadTasks(project)));
    }
    content.append(data.count ? list : empty("No projects yet."));
  } catch(error){content.append(empty(error.message));}
}
async function loadTasks(project) {
  const content = setContent(`Tasks · ${project.name}`);
  const form = node("form","panel");
  form.append(node("h2","","Add task"));
  const title=node("input"); title.required=true; title.placeholder="Task title";
  const field=node("label","field","Title"); field.append(title);
  const submit=node("button","primary","Add task"); submit.type="submit";
  form.append(field,submit);
  form.addEventListener("submit",async(event)=>{event.preventDefault();try{await api(`/api/v1/workspace/projects/${project.id}/tasks`,{method:"POST",body:JSON.stringify({title:title.value})});loadTasks(project);}catch(error){alert(error.message);}});
  content.append(form);
  try {
    const data=await api(`/api/v1/workspace/projects/${project.id}/tasks`);
    const list=node("div","list"); list.style.marginTop="16px";
    for(const task of data.items){list.append(listCard(task.title,`${task.status} · ${task.priority}`,task.status==="done"?"Done":"Complete",async()=>{try{await api(`/api/v1/workspace/tasks/${task.id}`,{method:"PATCH",body:JSON.stringify({status:"done"})});loadTasks(project);}catch(error){alert(error.message);}}));}
    content.append(data.count?list:empty("No tasks yet."));
  }catch(error){content.append(empty(error.message));}
}
async function loadAutomation() {
  const content=setContent("Automation");
  const panel=node("section","panel"); panel.append(node("h2","","Create workflow draft"));
  const form=node("form");
  const name=node("input"); name.required=true; name.placeholder="Workflow name";
  const definition=node("textarea"); definition.value=JSON.stringify({nodes:[{id:"start",type:"trigger.manual",config:{}}],edges:[]},null,2);
  const a=node("label","field","Name");a.append(name);
  const b=node("label","field","Workflow definition (JSON)");b.append(definition);
  const submit=node("button","primary","Save draft");submit.type="submit";
  form.append(a,b,submit);
  form.addEventListener("submit",async(event)=>{event.preventDefault();try{const parsed=JSON.parse(definition.value);await api("/api/v1/automation/workflows",{method:"POST",body:JSON.stringify({name:name.value,definition:parsed})});loadAutomation();}catch(error){alert(error.message);}});
  panel.append(form);content.append(panel);
  try {
    const data=await api("/api/v1/automation/workflows");
    const list=node("div","list");list.style.marginTop="16px";
    for(const workflow of data.items){
      const actions=node("div","actions");
      const validate=node("button","secondary","Validate");validate.type="button";validate.addEventListener("click",async()=>{try{const result=await api(`/api/v1/automation/workflows/${workflow.id}/validate`,{method:"POST"});alert(result.valid?JSON.stringify(result):result.errors.join("\n"));}catch(error){alert(error.message);}});
      actions.append(validate);
      if(workflow.status==="draft"){const activate=node("button","primary","Activate");activate.type="button";activate.addEventListener("click",async()=>{try{await api(`/api/v1/automation/workflows/${workflow.id}/activate`,{method:"POST"});loadAutomation();}catch(error){alert(error.message);}});actions.append(activate);}
      const item=listCard(workflow.name,`${workflow.status} · v${workflow.version}`,null,null);item.append(actions);list.append(item);
    }
    content.append(data.count?list:empty("No workflows yet."));
    content.append(node("div","notice","Activating a workflow validates and stores its definition. Queueing is not execution: no background worker or external provider is connected in this release."));
  }catch(error){content.append(empty(error.message));}
}
async function loadApprovals() {
  const content=setContent("Approvals");
  try{
    const data=await api("/api/v1/shared/approvals");
    const list=node("div","list");
    for(const item of data.items){
      const actions=node("div","actions");
      if(item.status==="pending"){
        for(const decision of ["approved","rejected"]){
          const button=node("button",decision==="approved"?"primary":"danger",decision);button.type="button";
          button.addEventListener("click",async()=>{try{await api(`/api/v1/shared/approvals/${item.id}/decision`,{method:"POST",body:JSON.stringify({decision})});loadApprovals();}catch(error){alert(error.message);}});
          actions.append(button);
        }
      }
      const row=listCard(item.title,`${item.resource_type} · ${item.resource_id} · ${item.status}`,null,null);row.append(actions);list.append(row);
    }
    content.append(data.count?list:empty("No approval requests."));
  }catch(error){content.append(empty(error.message));}
}
async function renderPage(){
  const pages={workspace:loadWorkspace,raksha:loadRaksha,activity:loadActivity,sites:loadSiteAttendance,attendance:loadAttendanceSync,overview:loadOverview,launcher:loadLauncher,departments:loadDepartments,modules:loadModules,projects:loadProjects,automation:loadAutomation,approvals:loadApprovals};
  await (pages[state.page]||loadWorkspace)();
}
async function boot(){
  if("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(()=>{});
  try{await api("/health/live");$("api-status").textContent="API online";}catch{$("api-status").textContent="API unavailable";}
  if(state.token){try{state.user=await api("/api/v1/auth/me");showApp();}catch{sessionStorage.removeItem("uos_access_token");state.token=null;showLogin();}}
  else showLogin();
}
boot();
