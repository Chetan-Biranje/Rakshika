/* Passphrase-protected attendance drafts. No credentials or assignment lists stored. */
(function (root) {
  "use strict";
  const encoder = new TextEncoder();
  const decoder = new TextDecoder("utf-8", {fatal:true});
  const ITERATIONS = 600000;
  const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
  const MAX_ENTRIES = 100;
  const PREFIX = "uos.attendance.vault.v1.";

  function bytesToBase64(bytes) {
    let value = "";
    for (const byte of bytes) value += String.fromCharCode(byte);
    return btoa(value);
  }

  function fromBase64(value) {
    return Uint8Array.from(atob(value), char => char.charCodeAt(0));
  }

  async function scopeName(profile, kind) {
    if (!profile?.tenant_id || !profile?.id) throw Error("Sign in before opening an offline vault.");
    const digest = await root.crypto.subtle.digest("SHA-256",
      encoder.encode(JSON.stringify([profile.tenant_id, profile.id])));
    return PREFIX + (kind === "worker" ? "worker." : "") + Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2,"0")).join("");
  }

  async function derive(passphrase, salt) {
    const material = await root.crypto.subtle.importKey("raw",encoder.encode(passphrase),
      "PBKDF2",false,["deriveKey"]);
    return root.crypto.subtle.deriveKey({name:"PBKDF2",hash:"SHA-256",salt,iterations:ITERATIONS},
      material,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
  }

  function validateEntries(entries, kind) {
    if (!Array.isArray(entries) || entries.length > MAX_ENTRIES) throw Error("Invalid offline queue.");
    const events = new Set();
    for (const entry of entries) {
      const body = entry?.body;
      if (!body || typeof body.event_id !== "string" ||
          !/^[0-9a-f-]{36}$/i.test(body.event_id) || events.has(body.event_id) ||
          (kind === "worker" ? (typeof body.site_id !== "string" || !/^[0-9a-f-]{36}$/i.test(body.site_id)) :
          (typeof body.employee_id !== "string" || body.employee_id.length > 36 ||
          typeof body.site_code !== "string" || !/^[A-Z0-9][A-Z0-9_-]{0,47}$/.test(body.site_code))) ||
          typeof body.work_date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(body.work_date) ||
          !Number.isInteger(body.minutes_worked) || body.minutes_worked < 0 || body.minutes_worked > 1440 ||
          !Number.isSafeInteger(entry.queuedAt) || entry.queuedAt <= 0 ||
          entry.queuedAt > Date.now() + 60000 ||
          Object.keys(body).sort().join(",") !== (kind === "worker" ? "event_id,minutes_worked,site_id,work_date" : "employee_id,event_id,minutes_worked,site_code,work_date")) {
        throw Error("Invalid offline attendance entry.");
      }
      events.add(body.event_id);
    }
  }

  function requirePlatform() {
    if (!root.isSecureContext || !root.crypto?.subtle || !root.navigator?.locks ||
        !root.localStorage) throw Error("Encrypted offline storage requires HTTPS and browser Web Locks support.");
  }

  async function open(profile, passphrase, kind = "supervisor") {
    if (!["worker", "supervisor"].includes(kind)) throw Error("Invalid vault type.");
    requirePlatform();
    if (typeof passphrase !== "string" || passphrase.length < 16 || passphrase.length > 256) {
      throw Error("Use a separate vault passphrase of 16–256 characters.");
    }
    const scope = await scopeName(profile, kind);
    return root.navigator.locks.request(scope,async()=>{
      let raw = root.localStorage.getItem(scope);
      if (raw && raw.length > 250000) throw Error("Offline vault is too large.");
      const envelope = raw === null ? null : JSON.parse(raw);
      if (envelope && (envelope.version !== 1 || typeof envelope.salt !== "string" ||
          typeof envelope.iv !== "string" || typeof envelope.ciphertext !== "string")) {
        throw Error("Unsupported or damaged offline vault.");
      }
      const salt = envelope ? fromBase64(envelope.salt) : root.crypto.getRandomValues(new Uint8Array(16));
      if (salt.length !== 16) throw Error("Invalid vault salt.");
      let key = await derive(passphrase,salt);
      const aad = encoder.encode(scope);
      let entries = [];
      if (envelope) {
        const iv = fromBase64(envelope.iv);
        if (iv.length !== 12) throw Error("Invalid vault nonce.");
        try {
          const plain = await root.crypto.subtle.decrypt({name:"AES-GCM",iv,additionalData:aad},
            key,fromBase64(envelope.ciphertext));
          entries = JSON.parse(decoder.decode(plain));
          validateEntries(entries, kind);
        } catch {
          throw Error("Wrong passphrase or damaged vault; encrypted data was not changed.");
        }
      }

      async function save(next) {
        validateEntries(next, kind);
        const snapshot = next.map(entry=>({body:{...entry.body},queuedAt:entry.queuedAt}));
        return root.navigator.locks.request(scope,async()=>{
          if (!key) throw Error("Offline vault is locked.");
          if (root.localStorage.getItem(scope) !== raw) {
            throw Error("Vault changed in another tab. Lock and reopen it before editing.");
          }
          const iv = root.crypto.getRandomValues(new Uint8Array(12));
          const ciphertext = await root.crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad},
            key,encoder.encode(JSON.stringify(snapshot)));
          if (!key) throw Error("Offline vault is locked.");
          const nextRaw = JSON.stringify({version:1,salt:bytesToBase64(salt),iv:bytesToBase64(iv),
            ciphertext:bytesToBase64(new Uint8Array(ciphertext))});
          root.localStorage.setItem(scope,nextRaw);
          raw = nextRaw;
        });
      }

      // Persist an authenticated empty envelope immediately for a new vault,
      // without re-entering the same Web Lock.
      if (raw === null) {
        const iv = root.crypto.getRandomValues(new Uint8Array(12));
        const ciphertext = await root.crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:aad},
          key,encoder.encode("[]"));
        raw = JSON.stringify({version:1,salt:bytesToBase64(salt),iv:bytesToBase64(iv),
          ciphertext:bytesToBase64(new Uint8Array(ciphertext))});
        root.localStorage.setItem(scope,raw);
      }
      return {
        entries,
        save,
        expired: entry=>Date.now()-entry.queuedAt > MAX_AGE_MS,
        lock:()=>{key=null;entries.splice(0);}
      };
    });
  }

  root.UOSAttendanceVault = Object.freeze({open});
})(globalThis);
