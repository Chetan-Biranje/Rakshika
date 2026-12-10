"use strict";

const status = document.getElementById("status");
const summary = document.getElementById("summary");
const forecastStatus = document.getElementById("forecast-status");
const forecastData = document.getElementById("forecast-data");
const forecastButton = document.getElementById("forecast");
const refreshButton = document.getElementById("refresh");
let busy = false;

async function api(path) {
  const token = sessionStorage.getItem("uos_access_token");
  if (!token) throw new Error("Sign in to the same-origin Universal-OS console first.");
  const response = await fetch(new URL(path, window.location.href), {
    headers: {"Authorization": "Bearer " + token},
    cache: "no-store", redirect: "error", credentials: "same-origin"
  });
  if (response.status === 401) throw new Error("Sign in again.");
  if (response.status === 403) throw new Error("Your role or commercial license does not allow this request.");
  if (!response.ok) throw new Error("Billing data is unavailable.");
  return response.json();
}

function showCounts(element, counts) {
  element.replaceChildren();
  for (const [label, value] of Object.entries(counts)) {
    const term = document.createElement("dt");
    const detail = document.createElement("dd");
    term.textContent = label.replaceAll("_", " ");
    detail.textContent = String(value);
    element.append(term, detail);
  }
}

function setBusy(value) {
  busy = value;
  refreshButton.disabled = value;
  forecastButton.disabled = value;
}

async function refresh() {
  if (busy) return;
  setBusy(true);
  summary.hidden = true;
  forecastData.replaceChildren();
  forecastStatus.textContent = "";
  status.textContent = "Loading billing status…";
  try {
    const data = await api("summary");
    showCounts(document.getElementById("licenses"), data.licenses.counts);
    showCounts(document.getElementById("sandbox"), data.sandbox.counts);
    summary.hidden = false;
    status.textContent = "Current tenant only. Test payments are not revenue.";
  } catch (error) {
    status.textContent = error.message;
  } finally {
    setBusy(false);
  }
}

async function forecast() {
  if (busy) return;
  setBusy(true);
  forecastData.replaceChildren();
  forecastStatus.textContent = "Checking paid reporting access…";
  try {
    const data = await api("renewal-forecast");
    showCounts(forecastData, {expiring_paid_licenses: data.expiring_count,
      ...data.by_plan, indicative_catalogue_inr: data.catalogue_total_minor / 100});
    forecastStatus.textContent = "30-day expiry forecast. Catalogue value is not revenue or a charge.";
  } catch (error) {
    forecastStatus.textContent = error.message;
    if (sessionStorage.getItem("uos_access_token") === null) summary.hidden = true;
  } finally {
    setBusy(false);
  }
}

refreshButton.addEventListener("click", refresh);
forecastButton.addEventListener("click", forecast);
window.addEventListener("pagehide", () => {
  summary.hidden = true;
  forecastData.replaceChildren();
});
window.addEventListener("pageshow", refresh);
