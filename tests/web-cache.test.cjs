const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");

function harness() {
  const handlers = {};
  const removed = [];
  const cache = { addAll: async () => {}, match: async () => "offline-shell" };
  const self = {
    location: { origin: "https://uos.example" },
    addEventListener: (name, handler) => { handlers[name] = handler; },
    skipWaiting: async () => {},
    clients: { claim: async () => {} }
  };
  const previousCaches = Array.from({ length: 24 }, (_, index) => `universal-os-shell-v${index + 1}`);
  const caches = {
    open: async () => cache,
    keys: async () => [...previousCaches, "universal-os-shell-v25", "other-app"],
    delete: async key => { removed.push(key); }
  };
  vm.runInNewContext(fs.readFileSync("web/sw.js", "utf8"), {
    self, caches, URL, Request, Response, fetch: async () => { throw Error("offline"); }
  });
  return { handlers, removed, previousCaches };
}

test("old private-response cache is removed without deleting other app caches", async () => {
  const { handlers, removed, previousCaches } = harness();
  let promise;
  handlers.activate({ waitUntil: p => { promise = p; } });
  await promise;
  assert.deepEqual(removed, previousCaches);
});

test("API, arbitrary paths, authenticated and cross-origin requests bypass cache", () => {
  const { handlers } = harness();
  for (const [url, auth, method] of [
    ["https://uos.example/api/v1/auth/me", true, "GET"],
    ["https://uos.example/api/v1/tenants/me/launcher", true, "GET"],
    ["https://uos.example/api/v1/tenants/me/departments", true, "GET"],
    ["https://uos.example/api/v1/departments/D17/work-items", true, "GET"],
    ["https://uos.example/api/v1/fabrication/daily-reports", true, "GET"],
    ["https://uos.example/api/v1/fabrication/work-orders", true, "GET"],
    ["https://uos.example/api/v1/fabrication/site-grants", true, "GET"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/quality", true, "GET"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/quality/test/decision", true, "POST"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/materials", true, "GET"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/materials/issue", true, "POST"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/job-cards", true, "GET"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/job-cards/test/progress", true, "POST"],
    ["https://uos.example/api/v1/fabrication/work-orders/test/progress", true, "POST"],
    ["https://uos.example/api/v1/business/employees", true, "GET"],
    ["https://uos.example/api/v1/business/expenses", true, "GET"],
    ["https://uos.example/api/v1/business/payroll-drafts", true, "GET"],
    ["https://uos.example/api/v1/business/attendance", true, "GET"],
    ["https://uos.example/api/v1/operations/dashboard", true, "GET"],
    ["https://uos.example/api/v1/operations/dashboard?site_code=SITE-A", true, "GET"],
    ["https://uos.example/api/v1/business/shift-rosters", true, "GET"],
    ["https://uos.example/api/v1/business/attendance-corrections", true, "POST"],
    ["https://uos.example/api/v1/accounting/journals", true, "GET"],
    ["https://uos.example/api/v1/erp/sales-orders", true, "GET"],
    ["https://uos.example/api/v1/attendance-sync/assignments", true, "GET"],
    ["https://uos.example/api/v1/attendance-sync/events", true, "POST"],
    ["https://uos.example/api/v1/attendance-evidence/test", true, "GET"],
    ["https://uos.example/api/v1/warehouse/locations", true, "GET"],
    ["https://uos.example/api/v1/warehouse/balances", true, "GET"],
    ["https://uos.example/api/v1/warehouse/movements", true, "POST"],
    ["https://uos.example/api/v1/warehouse/identifier-lookup?value=SYN-01", true, "GET"],
    ["https://uos.example/api/v1/erp/sales-orders/test/reserve", true, "POST"],
    ["https://uos.example/api/v1/workspace/projects", false, "GET"],
    ["https://uos.example/private", false, "GET"],
    ["https://uos.example/app.js", true, "GET"],
    ["https://uos.example/app.js?private=1", false, "GET"],
    ["https://other.example/app.js", false, "GET"],
    ["https://uos.example/app.js", false, "POST"]
  ]) {
    handlers.fetch({
      request: { url, method, headers: { has: () => auth } },
      respondWith: () => assert.fail("Private or non-shell request intercepted")
    });
  }
});

test("static assets can fall back to offline shell", async () => {
  const { handlers } = harness();
  let promise;
  handlers.fetch({
    request: { url: "https://uos.example/app.js", method: "GET", headers: { has: () => false } },
    respondWith: p => { promise = p; }
  });
  assert.equal(await promise, "offline-shell");
});
