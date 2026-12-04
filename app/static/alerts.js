"use strict";
// Alerts on this device (4 Dec 2026): web push for the installed app on iPhone (Add to Home Screen, iOS 16.4+) and Mac (Safari > File >
// Add to Dock, or Chrome's install). Permission is asked only after a tap (Safari requires it). The alert secret is kept in this
// device's storage and sent as X-Push-Secret. Relies on $ and esc (app.js).

const AL = { key: "qs_push_secret", labelKey: "qs_push_label" };

function alDevice() {
  const ua = navigator.userAgent;
  const ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  return ios ? (/iPad/.test(ua) || navigator.maxTouchPoints > 1 && !/iPhone/.test(ua) ? "iPad" : "iPhone") : /Mac/.test(ua) ? "Mac" : "Computer";
}
function alInstalled() { return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true; }
function alSupported() { return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window; }
function alHeaders() { return { "Content-Type": "application/json", "X-Push-Secret": localStorage.getItem(AL.key) || "" }; }
function alMsg(t) { $("#alMsg").textContent = t || ""; }

function alB64(s) {
  const pad = "=".repeat((4 - (s.length % 4)) % 4);
  const raw = atob((s + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

async function alSub() {
  if (!alSupported()) return null;
  const reg = await navigator.serviceWorker.getRegistration("/");
  return reg ? reg.pushManager.getSubscription() : null;
}

async function alStatus() {
  const st = $("#alStatus"), inst = $("#alInstall");
  const dev = alDevice();
  inst.hidden = true;
  if (!alInstalled() && (dev === "iPhone" || dev === "iPad")) {
    st.textContent = "Not installed yet";
    inst.hidden = false;
    inst.innerHTML = `<b>Install first:</b> in Safari tap <b>Share</b> → <b>Add to Home Screen</b> → <b>Add</b>. Then open Edge Analyst from its Home Screen icon and enable alerts there (iPhone only allows notifications for installed apps).`;
    return;
  }
  if (!alSupported()) {
    st.textContent = "Not supported in this browser";
    if (dev === "Mac") { inst.hidden = false; inst.innerHTML = `In Safari choose <b>File</b> → <b>Add to Dock</b>, then open Edge Analyst from the Dock (or use Chrome's install button in the address bar).`; }
    return;
  }
  if (!alInstalled() && dev === "Mac") {
    inst.hidden = false;
    inst.innerHTML = `Tip: install it first: Safari → <b>File</b> → <b>Add to Dock</b> (Chrome: the install icon in the address bar), then open the installed app to enable alerts. A browser tab works too while it's allowed notifications.`;
  }
  if (Notification.permission === "denied") { st.textContent = "Blocked (allow notifications for Edge Analyst in Settings, then reopen)"; return; }
  const sub = await alSub().catch(() => null);
  st.textContent = sub && Notification.permission === "granted" ? "Enabled" : "Not enabled";
}

async function alDevices() {
  const ul = $("#alDevices");
  if (!localStorage.getItem(AL.key)) { ul.innerHTML = `<li class="muted">Type the alert code to see your devices.</li>`; return; }
  try {
    const r = await fetch("/api/push/devices", { headers: alHeaders() });
    if ((r.status === 401 || r.status === 403)) { ul.innerHTML = `<li class="muted">Wrong alert code: check it letter by letter (it starts with a lowercase r).</li>`; return; }
    const d = await r.json();
    ul.innerHTML = d.devices.length ? d.devices.map((x) => `<li><b>${esc(x.label || "Device")}</b> · added ${new Date(x.created_utc * 1000).toLocaleDateString()}${x.last_ok_utc ? ` · last alert ${new Date(x.last_ok_utc * 1000).toLocaleString()}` : ""}${x.last_error ? ` · <span class="muted">last error ${esc(x.last_error)}</span>` : ""}
      <button type="button" class="btn" data-rm="${esc(x.id)}">Remove</button></li>`).join("") : `<li class="muted">None yet.</li>`;
    ul.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", async () => {
      await fetch("/unsubscribe", { method: "POST", headers: alHeaders(), body: JSON.stringify({ id: b.dataset.rm }) });
      alDevices();
    }));
  } catch (e) { ul.innerHTML = `<li class="muted">Couldn't load the list.</li>`; }
}

function alSave() {
  const s = $("#alSecret").value.replace(/\s+/g, ""), l = $("#alLabel").value.trim();
  if (s) localStorage.setItem(AL.key, s);
  localStorage.setItem(AL.labelKey, l || alDevice());
}

async function alEnable() {
  alSave();
  alMsg("");
  if (!localStorage.getItem(AL.key)) { alMsg("Type the alert code first."); return; }
  if (!alSupported()) { alMsg("This browser can't receive push here. On iPhone, open the installed app from the Home Screen."); return; }
  try {
    const perm = await Notification.requestPermission();  // straight after the tap: Safari requires a user gesture
    if (perm !== "granted") { alMsg("Notifications weren't allowed. Allow them in Settings for Edge Analyst, then try again."); alStatus(); return; }
    const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
    await navigator.serviceWorker.ready;
    const k = await (await fetch("/api/push/key")).json();
    if (!k.key) { alMsg("The server has no push key yet."); return; }
    let sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: alB64(k.key) });
    const r = await fetch("/subscribe", { method: "POST", headers: alHeaders(), body: JSON.stringify({ subscription: sub.toJSON(), label: localStorage.getItem(AL.labelKey) || alDevice() }) });
    if ((r.status === 401 || r.status === 403)) { alMsg("Wrong alert code: check it letter by letter (it starts with a lowercase r)."); return; }
    if (!r.ok) { alMsg("Couldn't save this device."); return; }
    alMsg("Alerts are on for this device. Tap “Send test notification” to check.");
  } catch (e) { alMsg(`Couldn't enable alerts: ${e.message || e}`); }
  alStatus(); alDevices();
}

async function alDisable() {
  alMsg("");
  try {
    const sub = await alSub();
    if (sub) {
      await fetch("/unsubscribe", { method: "POST", headers: alHeaders(), body: JSON.stringify({ endpoint: sub.endpoint }) }).catch(() => {});
      await sub.unsubscribe();
    }
    alMsg("Alerts are off on this device.");
  } catch (e) { alMsg("Couldn't turn alerts off here."); }
  alStatus(); alDevices();
}

async function alTest() {
  alSave();
  alMsg("Sending…");
  try {
    const r = await fetch("/test-push", { method: "POST", headers: alHeaders() });
    if ((r.status === 401 || r.status === 403)) { alMsg("Wrong alert code: check it letter by letter (it starts with a lowercase r)."); return; }
    const d = await r.json();
    alMsg(d.sent ? `Sent to ${d.sent} device${d.sent > 1 ? "s" : ""}${d.failed ? ` (${d.failed} failed)` : ""}${d.removed ? `; removed ${d.removed} expired` : ""}.` : `Nothing sent: ${d.skipped || "every device failed"}.`);
  } catch (e) { alMsg("Couldn't send the test."); }
  alDevices();
}

function openAlerts() {
  const dlg = $("#alertsDialog");
  $("#alSecret").value = localStorage.getItem(AL.key) || "";
  $("#alLabel").value = localStorage.getItem(AL.labelKey) || alDevice();
  alMsg("");
  dlg.showModal();
  alStatus(); alDevices();
}

document.addEventListener("DOMContentLoaded", () => {
  $("#alertsBtn")?.addEventListener("click", openAlerts);
  $("#alEnable")?.addEventListener("click", alEnable);
  $("#alDisable")?.addEventListener("click", alDisable);
  $("#alTest")?.addEventListener("click", alTest);
  $("#alSecret")?.addEventListener("change", () => { alSave(); alDevices(); alMsg("Code saved on this device. Now tap “Enable alerts on this device”."); });
});
