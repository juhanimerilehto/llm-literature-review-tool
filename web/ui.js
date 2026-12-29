let batch = { papers: [] },
  active = 0,
  pageNo = 0,
  field = "",
  requestId = 0,
  edited = false,
  config = {};
const list = () => batch.papers,
  paper = () => list()[active],
  entries = (p) => Object.entries(p.fields || {});
function tally() {
  $("#summary").textContent =
    list().length +
    " studies   /   " +
    list().filter((p) => p.decision && p.decision !== "pending").length +
    " screened" +
    (batch.cached ? "  /  Saved example" : "");
  const notes = [
    ...(batch.warnings || []),
    ...(batch.duplicates || []).map(
      (d) => "Duplicate · " + (typeof d === "string" ? d : JSON.stringify(d)),
    ),
  ];
  $("#notes").textContent =
    notes.join(" · ") || "Check market, horizon, units and period before comparing results.";
  const q = $("#search").value.toLowerCase();
  $("#papers").innerHTML =
    list()
      .map((p, i) =>
        (p.title + " " + p.file).toLowerCase().includes(q)
          ? '<button data-index="' +
            i +
            '" class="' +
            (active === i ? "focus" : "") +
            '"><div class="between"><small>' +
            String(i + 1).padStart(2, "0") +
            "</small><small>" +
            esc(p.decision || "Pending") +
            "</small></div>" +
            esc(p.title || p.file) +
            "</button>"
          : "",
      )
      .join("") || "No results";
}
function render() {
  tally();
  const p = paper();
  if (!p) throw Error("No readable papers");
  $("#paper").textContent = p.title || p.file;
  $("#file").textContent = p.file;
  $("#pageCount").textContent = p.pages + " pp";
  $("#alternatives").innerHTML =
    (p.candidates || [])
      .map(
        (v, i) =>
          '<button data-candidate="' +
          i +
          '">p. ' +
          esc(v.page) +
          " · " +
          esc(v.quote) +
          "</button>",
      )
      .join("") || "No further matches";
  $("#decision").value = p.decision || "pending";
  $("#reason").value = p.reason || "";
  $("#fields").innerHTML = entries(p)
    .map(
      ([k, v]) =>
        '<section class="entry ' +
        (field === k ? "focus" : "") +
        '"><button data-field="' +
        esc(k) +
        '" ' +
        '><span class="between"><b>' +
        esc(k.replaceAll("_", " ")) +
        "</b><small>" +
        (v?.page ? "p. " + esc(v.page) + " ↗" : "Unresolved") +
        '</small></span><span class="quote">' +
        esc(v?.quote || "No passage located") +
        "</span></button>" +
        (v?.page
          ? '<button class="verify" data-accept="' +
            esc(k) +
            '">' +
            (v.accepted ? "✓ Accepted · undo" : "Check & accept") +
            "</button>"
          : "") +
        "</section>",
    )
    .join("");
}
async function inspect(n, quote = "") {
  const seq = ++requestId;
  $("#match").textContent = "Checking source…";
  $("#image").hidden = true;
  $("#text").textContent = "";
  const v = await api({
    op: "page",
    path: config.path || "",
    file: paper().file,
    sha256: paper().sha256,
    page: n,
    quote,
  });
  if (seq !== requestId) return null;
  pageNo = n;
  $("#image").src = v.image;
  $("#image").hidden = false;
  $("#text").textContent = v.text;
  $("#pg").textContent = "Page " + n + " / " + paper().pages;
  $("#prev").disabled = n <= 1;
  $("#next").disabled = n >= paper().pages;
  $("#match").textContent = quote
    ? v.matched
      ? "Passage located · verify context"
      : "Passage could not be verified"
    : "Reading original page";
  $("#source").scrollTop = 0;
  return v;
}
async function choose(i, k) {
  const priorPage = i === active && pageNo ? pageNo : 1;
  active = i;
  const p = paper();
  if (!p) throw Error("No papers found");
  field = k || entries(p).find(([_, v]) => v?.page)?.[0] || "";
  render();
  const v = p.fields[field];
  $("#replace").textContent = "Verify and replace " + (field || "field");
  if (p.pages) await inspect(v?.page || Math.min(priorPage, p.pages), v?.quote || "");
  else {
    $("#image").hidden = true;
    $("#match").textContent = "Document requires manual review";
  }
}
function matrix(on) {
  $("#desk").hidden = on;
  $("#table").hidden = !on;
  $("#matrix").classList.toggle("selected", on);
  $("#reader").classList.toggle("selected", !on);
  if (!on) return;
  const keys = [...new Set(list().flatMap((p) => Object.keys(p.fields)))];
  $("#table").innerHTML =
    "<table><thead><tr><th>Study</th>" +
    keys.map((k) => "<th>" + esc(k) + "</th>").join("") +
    "</tr></thead><tbody>" +
    list()
      .map(
        (p, i) =>
          "<tr><td>" +
          esc(p.title || p.file) +
          "<br><small>" +
          esc(p.decision || "Pending") +
          "</small></td>" +
          keys
            .map((k) => {
              const v = p.fields[k];
              return (
                "<td>" +
                (v?.page
                  ? '<button data-index="' +
                    i +
                    '" data-field="' +
                    esc(k) +
                    '"><small>' +
                    (v.accepted ? "✓ Accepted" : "Candidate") +
                    " · p. " +
                    esc(v.page) +
                    "</small><br>" +
                    esc(v.quote) +
                    "</button>"
                  : '<button data-index="' +
                    i +
                    '" data-field="' +
                    esc(k) +
                    '">Unresolved · inspect</button>') +
                "</td>"
              );
            })
            .join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table>";
}
async function screen(sample = false) {
  if (edited && !confirm("Discard unsaved decisions?")) return;
  const conf = sample
    ? {}
    : {
        op: "review",
        path: $("#path").value.trim(),
        question: $("#question").value.trim(),
        preset: $("#preset").value,
      };
  const result = await api(sample ? { op: "example" } : conf, !sample);
  if (!result.papers?.length) throw Error("No papers found");
  batch = result;
  config = conf;
  edited = false;
  matrix(false);
  $("#settings").hidden = true;
  await choose(0);
}
$("#alternatives").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const p = paper(),
    v = p.candidates[+b.dataset.candidate];
  if (p.fields.question?.accepted && !confirm("Replace the approved passage?")) return;
  p.fields.question = { ...v, accepted: false };
  edited = true;
  choose(active, "question");
};
$("#replace").onclick = async () => {
  if (!field) return fail("Select a field");
  const q = $("#custom").value.trim(),
    n = pageNo,
    p = paper(),
    k = field;
  if (!q) return fail("Copy a passage from the page text.");
  const v = await inspect(n, q);
  if (!v?.matched) return fail("Quotation not located on page " + n);
  p.fields[k] = { quote: q, page: n, accepted: false };
  edited = true;
  $("#custom").value = "";
  render();
};
$("#new").onclick = () => ($("#settings").hidden = !$("#settings").hidden);
$("#review").onclick = () => screen();
$("#search").oninput = tally;
$("#papers").onclick = (e) => {
  const b = e.target.closest("button");
  if (b) choose(+b.dataset.index);
};
$("#fields").onclick = async (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.field) return choose(active, b.dataset.field);
  const k = b.dataset.accept,
    v = paper().fields[k];
  if (!v.accepted) {
    const check = await inspect(v.page, v.quote);
    if (!check?.matched) throw Error("Unable to verify this quote on the source page");
  }
  v.accepted = !v.accepted;
  edited = true;
  field = k;
  render();
};
$("#prev").onclick = () => inspect(pageNo - 1);
$("#next").onclick = () => inspect(pageNo + 1);
$("#zoom").onclick = () => {
  const on = $("#viewer").classList.toggle("zoom");
  $("#zoom").textContent = on ? "Close" : "Enlarge";
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && $("#viewer").classList.contains("zoom")) $("#zoom").click();
});
$("#record").onclick = () => {
  const d = $("#decision").value,
    r = $("#reason").value.trim();
  if (d === "exclude" && !r) return fail("Record an exclusion reason");
  Object.assign(paper(), { decision: d, reason: r });
  edited = true;
  tally();
  statusText("Decision recorded · save session");
};
$("#reader").onclick = () => matrix(false);
$("#matrix").onclick = () => matrix(true);
$("#table").onclick = (e) => {
  const b = e.target.closest("button");
  if (b) {
    matrix(false);
    choose(+b.dataset.index, b.dataset.field);
  }
};
$("#exports").onclick = () => ($("#outbar").hidden = !$("#outbar").hidden);
$("#write").onclick = async () => {
  const v = await api({ ...config, op: "export", papers: list(), output: $("#out").value });
  $("#notice").textContent = v.files.length + " files saved";
};
$("#save").onclick = () => {
  save("review-session.json", { config, batch });
  edited = false;
};
$("#restore").onchange = async (e) => {
  const s = JSON.parse(await e.target.files[0].text());
  if (Array.isArray(s)) throw Error("This is an exported evidence list. Choose the file from Save session instead.");
  if (!Array.isArray(s.batch?.papers) || !s.batch.papers.length) throw Error("Invalid session");
  if (edited && !confirm("Replace the current session?")) return;
  config = s.config || {};
  batch = s.batch;
  edited = false;
  matrix(false);
  await choose(0);
};
window.onbeforeunload = (e) => {
  if (edited) {
    e.preventDefault();
    e.returnValue = true;
  }
};
screen(true);
