"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const esc = (v) =>
  String(v ?? "").replace(
    /[<>&"']/g,
    (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&#39;" })[c],
  );
const num = (n, d = 2) => Number(n).toLocaleString("en-GB", { maximumFractionDigits: d });
const statusText = (m) => ($("#status").textContent = m);
const post = (path, a) =>
  fetch(path, {
    method: "POST",
    headers: { "X-Local-App": "1", "Content-Type": "application/json" },
    body: JSON.stringify(a),
  });
let running = null;
async function api(a = {}, long = false) {
  if (long && running) throw Error("A job is already running");
  const start = performance.now();
  const timer = setInterval(
    () => statusText("Working · " + Math.floor((performance.now() - start) / 1000) + " s"),
    500,
  );
  statusText("Working…");
  if (long) {
    a._job = running = crypto.randomUUID();
    $("#stop").hidden = false;
  }
  try {
    const r = await post("/run", a),
      v = await r.json();
    if (!r.ok || v.error) throw Error(v.error || r.statusText);
    statusText("Ready · " + num(v.ms, 1) + " ms");
    return v.result;
  } finally {
    clearInterval(timer);
    if (long) {
      running = null;
      $("#stop").hidden = true;
    }
  }
}
$("#stop").onclick = () => post("/stop", { id: running });
function fail(e) {
  $("#error").hidden = false;
  $("#message").textContent = String(e?.message || e);
  statusText("Needs attention");
}
window.addEventListener("unhandledrejection", (e) => fail(e.reason));
window.addEventListener("error", (e) => fail(e.error || e.message));
$("#dismiss").onclick = () => ($("#error").hidden = true);
function save(name, value, mime = "application/json") {
  const url = URL.createObjectURL(
    new Blob([typeof value === "string" ? value : JSON.stringify(value, null, 2)], { type: mime }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function langSwitch(apply) {
  const btn = $("#lang");
  let fi = localStorage.getItem("language") === "fi";
  function paint() {
    document.documentElement.lang = fi ? "fi" : "en";
    btn.textContent = fi ? "EN" : "FI";
    $$("[data-fi]").forEach((n) => {
      n.dataset.en ??= n.textContent;
      n.textContent = fi ? n.dataset.fi : n.dataset.en;
    });
    apply(fi);
  }
  btn.hidden = false;
  btn.onclick = () => {
    fi = !fi;
    localStorage.setItem("language", fi ? "fi" : "en");
    paint();
  };
  paint();
}
