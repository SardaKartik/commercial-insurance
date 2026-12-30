/*
  Tarnfield Triage Desk - frontend logic.

  What this file does:
    1. Shows whether the backend is running (GET /health), and can test the AI (GET /health/llm)
    2. Lets the user pick the 4 files, or drop them all at once (we work out which is which)
    3. Sends them to POST /triage
    4. Shows the result: verdict, summary, problems, broker email, details

  Safety note: everything from the server is put on the page with textContent
  (never innerHTML), so text inside documents can't run as code in the browser.
*/

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------
// Where the backend runs, worked out from how this page was opened:
//   - Page opened from "python -m http.server 5500" (frontend served on its own)
//       -> call the local backend on port 8000
//   - Page served BY the backend itself (http://127.0.0.1:8000/ locally, or on Render)
//       -> same address, so "" (calls go to /health, /triage on the same server)
const API_BASE = window.location.port === "5500" ? "http://127.0.0.1:8000" : "";

// The 4 upload boxes: name used by the API -> file type we accept
const FIELDS = {
  email: ".txt",
  application: ".pdf",
  property_schedule: ".xlsx",
  loss_runs: ".pdf",
};

// Plain-English meaning of each verdict, shown in the banner
const VERDICT_TEXT = {
  GREEN: { icon: "🟢", action: "Send to an underwriter to price" },
  AMBER: { icon: "🟡", action: "Ask the broker to fix the paperwork" },
  RED:   { icon: "🔴", action: "Politely decline" },
};

// Messages shown while waiting (the agent takes about 2-3 seconds)
const LOADING_STEPS = [
  "Checking the uploads",
  "Reading the building list",
  "Reading the PDFs with Sarvam",
  "Cross-checking the documents",
  "Checking Tarnfield's rules",
  "Writing the summary and broker email",
];

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);

/** Create an element safely: el("td", {class: "x"}, "text", childNode, ...) */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : String(child));   // text is always added as text
  }
  return node;
}

/** 7250000 -> "$7,250,000" */
function money(value) {
  return typeof value === "number"
    ? value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 })
    : "—";
}

/** Build a table from a header list and rows (each row = list of cells) */
function table(headers, rows) {
  return el("div", { class: "table-wrap" },
    el("table", {},
      el("thead", {}, el("tr", {}, ...headers.map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows.map((cells) => el("tr", {}, ...cells.map((c) => el("td", {}, c))))),
    ),
  );
}

// ---------------------------------------------------------------------------
// 1. Server status
// ---------------------------------------------------------------------------
function setStatus(state, text) {
  const pill = $("api-status");
  pill.className = `pill pill-${state}`;   // pill-ok / pill-down / pill-checking
  pill.textContent = text;
}

async function checkServer() {
  try {
    const response = await fetch(`${API_BASE}/health`);
    if (!response.ok) throw new Error();
    setStatus("ok", "Server online");
  } catch {
    setStatus("down", "Server offline: start the backend");
  }
}

async function testAI() {
  setStatus("checking", "Testing AI…");
  try {
    const response = await fetch(`${API_BASE}/health/llm`);
    const data = await response.json();
    if (response.ok && data.status === "ok") setStatus("ok", `AI connected (${data.latency_ms} ms)`);
    else setStatus("down", "AI not reachable");
  } catch {
    setStatus("down", "Server offline: start the backend");
  }
}

// ---------------------------------------------------------------------------
// 2. Choosing files
// ---------------------------------------------------------------------------
const form = $("triage-form");
const inputs = {};
for (const name of Object.keys(FIELDS)) {
  inputs[name] = form.querySelector(`input[name="${name}"]`);
  inputs[name].addEventListener("change", () => showFileName(name));
}

/** Show the chosen file's name under its box, and colour the box green */
function showFileName(name) {
  const file = inputs[name].files[0];
  const box = inputs[name].closest(".file-field");
  box.querySelector(".file-name").textContent = file ? file.name : "No file chosen";
  box.classList.toggle("filled", Boolean(file));
}

/** Work out which box a dropped file belongs in, from its name */
function guessBox(fileName) {
  const name = fileName.toLowerCase();
  if (name.endsWith(".txt")) return "email";
  if (name.endsWith(".xlsx")) return "property_schedule";
  if (name.endsWith(".pdf")) return /loss|claim/.test(name) ? "loss_runs" : "application";
  return null;
}

/** Put a dropped file into an <input type="file"> (browsers need a DataTransfer for this) */
function putFileInBox(name, file) {
  const transfer = new DataTransfer();
  transfer.items.add(file);
  inputs[name].files = transfer.files;
  showFileName(name);
}

// Drag-and-drop: drop all 4 files at once
const dropzone = $("dropzone");
dropzone.addEventListener("dragover", (event) => { event.preventDefault(); dropzone.classList.add("dragging"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragging"));
dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropzone.classList.remove("dragging");
  hideError();

  const unknown = [];
  for (const file of event.dataTransfer.files) {
    const box = guessBox(file.name);
    if (box) putFileInBox(box, file);
    else unknown.push(file.name);
  }
  if (unknown.length) showError("These files weren't recognised:", unknown);
});

// Stop the browser opening a file if it's dropped outside the drop zone
window.addEventListener("dragover", (event) => event.preventDefault());
window.addEventListener("drop", (event) => event.preventDefault());

// ---------------------------------------------------------------------------
// Errors
// ---------------------------------------------------------------------------
function showError(message, items = []) {
  const box = $("form-error");
  box.replaceChildren(el("strong", {}, message));
  if (items.length) box.append(el("ul", {}, ...items.map((item) => el("li", {}, item))));
  box.hidden = false;
}

function hideError() {
  $("form-error").hidden = true;
}

// ---------------------------------------------------------------------------
// 3. Sending to the API
// ---------------------------------------------------------------------------
let loadingTimer = null;

function showLoading(on) {
  $("loading").hidden = !on;
  $("run-btn").disabled = on;
  clearInterval(loadingTimer);
  if (on) {
    let step = 0;
    $("loading-step").textContent = LOADING_STEPS[0];
    loadingTimer = setInterval(() => {
      step = Math.min(step + 1, LOADING_STEPS.length - 1);   // stay on the last message
      $("loading-step").textContent = LOADING_STEPS[step];
    }, 500);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();   // don't reload the page
  hideError();

  // Quick check in the browser first (the server checks again anyway)
  const missing = Object.entries(FIELDS)
    .filter(([name]) => !inputs[name].files[0])
    .map(([name, type]) => `${name} (${type})`);
  if (missing.length) {
    showError("Please upload all required files. Missing:", missing);
    return;
  }

  // Put the 4 files in a form, exactly like the /docs page does
  const formData = new FormData();
  for (const name of Object.keys(FIELDS)) formData.append(name, inputs[name].files[0]);

  $("results").hidden = true;
  showLoading(true);
  try {
    const response = await fetch(`${API_BASE}/triage`, { method: "POST", body: formData });
    const data = await response.json();
    if (!response.ok) {
      // 400 = something wrong with the files; 502 = Sarvam problem
      showError(data.error || "Something went wrong.", data.problems || []);
      return;
    }
    renderResults(data);
  } catch {
    showError("Could not reach the server. Is the backend running? (On Render's free plan it may take about a minute to wake up; try again.)");
  } finally {
    showLoading(false);
  }
});

// Clear everything and start again
$("reset-btn").addEventListener("click", () => {
  form.reset();
  for (const name of Object.keys(FIELDS)) showFileName(name);
  hideError();
  $("results").hidden = true;
});

// ---------------------------------------------------------------------------
// 4. Showing the result
// ---------------------------------------------------------------------------
function renderResults(data) {
  // Verdict banner
  const verdict = VERDICT_TEXT[data.verdict] || { icon: "", action: "" };
  $("verdict-banner").className = `verdict verdict-${data.verdict}`;
  $("verdict-label").textContent = `${verdict.icon} ${data.verdict}`;
  $("verdict-action").textContent = verdict.action;
  $("verdict-reason").textContent = data.verdict_reason;

  // Summary
  $("summary").textContent = data.summary;

  // Problems
  $("flag-count").textContent = data.flag_count;
  const flags = $("flags");
  if (data.flags.length === 0) {
    flags.replaceChildren(el("p", { class: "no-flags" }, "No problems found: complete, consistent and within Tarnfield's rules."));
  } else {
    flags.replaceChildren(table(
      ["Type", "Problem", "Source"],
      data.flags.map((f) => [
        el("span", { class: `badge badge-${f.type}` }, f.type),
        f.message,
        el("span", { class: "source" }, f.sources.join(", ")),
      ]),
    ));
  }

  // Broker email
  const email = data.broker_email;
  $("email-to").textContent = email.to || "(unknown)";
  $("email-subject").textContent = email.subject;
  $("email-body").textContent = email.body;
  $("written-by").textContent = data.written_by === "sarvam"
    ? "Written by Sarvam. Review before sending."
    : "Sarvam was unavailable, so a simple template was used. Review before sending.";

  // What the agent read
  renderDetails(data);

  // Raw JSON
  $("raw-json").textContent = JSON.stringify(data, null, 2);

  $("results").hidden = false;
  $("results").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderDetails(data) {
  const app = data.application;
  const sov = data.property_schedule;
  const loss = data.loss_runs;

  // Key facts
  const facts = [
    ["Business", app.business_name],
    ["Type", app.business_type],
    ["Description", app.description],
    ["State", app.state],
    ["Signed", app.signed ? "Yes" : "No"],
    ["Total value", `Application ${money(app.total_insured_value)} · Building list ${money(sov.total_insured_value)}`],
    ["Claims history", `${loss.years_covered.length} year(s) (${loss.years_covered.join(", ") || "none"}), ${loss.claim_count} claim(s)`],
  ];
  const factList = el("dl", { class: "facts" });
  for (const [label, value] of facts) factList.append(el("dt", {}, label), el("dd", {}, value ?? "—"));

  // Buildings
  const buildings = table(
    ["#", "Address", "City, State", "Year built", "Sprinklered", "Total value"],
    sov.locations.map((loc, i) => [
      i + 1, loc.address, `${loc.city}, ${loc.state}`, loc.year_built ?? "—",
      loc.sprinklered || "(blank)", money(loc.total_value),
    ]),
  );

  const parts = [factList, el("h4", { class: "details-title" }, "Buildings (from the Excel)"), buildings];

  // Claims (only if there are any)
  if (loss.claims.length) {
    parts.push(
      el("h4", { class: "details-title" }, "Claims (from the claims history)"),
      table(
        ["Date", "Type", "Description", "Amount", "Status"],
        loss.claims.map((c) => [c.date, c.type, c.description, money(c.amount), c.status]),
      ),
    );
  }
  $("details").replaceChildren(...parts);
}

// Copy the email (To + Subject + body) so it can be pasted into an email app
$("copy-email").addEventListener("click", async () => {
  const text = `To: ${$("email-to").textContent}\nSubject: ${$("email-subject").textContent}\n\n${$("email-body").textContent}`;
  const button = $("copy-email");
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied!";
  } catch {
    button.textContent = "Copy failed";
  }
  setTimeout(() => { button.textContent = "Copy email"; }, 1500);
});

// ---------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------
$("test-ai").addEventListener("click", testAI);
checkServer();
