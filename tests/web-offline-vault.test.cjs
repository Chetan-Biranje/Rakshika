const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const { webcrypto, randomUUID } = require("node:crypto");

function fixture() {
  const store = new Map();
  const context = vm.createContext({
    isSecureContext: true, crypto: webcrypto, TextEncoder, TextDecoder,
    btoa, atob, navigator: { locks: { request: async (_name, callback) => callback() } },
    localStorage: {
      getItem: key => store.get(key) ?? null,
      setItem: (key, value) => store.set(key, value),
    },
  });
  vm.runInContext(fs.readFileSync("web/offline-vault.js", "utf8"), context);
  return { vault: context.UOSAttendanceVault, store };
}

const account = { tenant_id: "synthetic-tenant", id: "synthetic-actor" };
const passphrase = "synthetic vault passphrase only";
function draft(queuedAt = Date.now()) {
  return { queuedAt, body: {
    event_id: randomUUID(), employee_id: "synthetic-employee",
    site_code: "SITE-01", work_date: "2026-12-01", minutes_worked: 480,
  }};
}

test("vault restores encrypted entries for the same account and passphrase", async () => {
  const { vault, store } = fixture();
  const opened = await vault.open(account, passphrase);
  const entry = draft();
  await opened.save([entry]);
  const raw = [...store.values()][0];
  assert.equal(raw.includes(entry.body.employee_id), false);
  assert.equal(raw.includes(entry.body.event_id), false);
  opened.lock();
  await assert.rejects(opened.save([]), /locked/);
  const reopened = await vault.open(account, passphrase);
  assert.equal(reopened.entries[0].body.event_id, entry.body.event_id);
  assert.equal(reopened.entries[0].body.minutes_worked, 480);
  const other = await vault.open({...account, id: "other-actor"}, passphrase);
  assert.equal(other.entries.length, 0);
});

test("wrong passphrase and tampering do not overwrite stored data", async () => {
  const { vault, store } = fixture();
  const opened = await vault.open(account, passphrase);
  await opened.save([draft()]);
  const [key, original] = [...store.entries()][0];
  await assert.rejects(vault.open(account, "different synthetic passphrase"), /Wrong passphrase/);
  assert.equal(store.get(key), original);
  const envelope = JSON.parse(original);
  const bytes = Buffer.from(envelope.ciphertext, "base64");
  bytes[0] ^= 1;
  envelope.ciphertext = bytes.toString("base64");
  const damaged = JSON.stringify(envelope);
  store.set(key, damaged);
  await assert.rejects(vault.open(account, passphrase), /damaged vault/);
  assert.equal(store.get(key), damaged);
});

test("stale tab cannot overwrite another saved snapshot", async () => {
  const { vault, store } = fixture();
  const first = await vault.open(account, passphrase);
  const second = await vault.open(account, passphrase);
  await first.save([draft()]);
  const committed = [...store.values()][0];
  await assert.rejects(second.save([draft()]), /another tab/);
  assert.equal([...store.values()][0], committed);
});

test("draft expiry and unexpected data fields are detected", async () => {
  const { vault } = fixture();
  const opened = await vault.open(account, passphrase);
  assert.equal(opened.expired(draft(Date.now() - 8 * 86400000)), true);
  assert.equal(opened.expired(draft()), false);
  const entry = draft();
  entry.body.photo = "not permitted";
  await assert.rejects(opened.save([entry]), /Invalid offline attendance entry/);
});
