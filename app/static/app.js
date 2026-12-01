const form = document.querySelector("#application");
const run = document.querySelector("#run");
const error = document.querySelector("#error");
const status = document.querySelector("#run-status");
const decision = document.querySelector("#decision");
const presets = [...document.querySelectorAll("[data-preset]")];
const fields = form.elements;
const checks = {
  document: ["▤", "Document & entity"],
  verification: ["◇", "KYB / registry & bank"],
  website: ["◎", "Website & policies"],
  triage: ["▥", "Final risk triage"],
};
const labels = {pass: "Passed", review: "Action needed", risk: "Risk flagged"};
const captions = {green: "Green Lane", amber: "Amber Lane", red: "Red Lane"};
const cards = {};
let configuration;

function node(tag, content = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = content;
  element.className = className;
  return element;
}

function list(items) {
  const element = node("ul");
  element.append(...items.map(item => node("li", item)));
  return element;
}

for (const [id, [icon, title]] of Object.entries(checks)) {
  const card = node("article", "", "check");
  const head = node("div", "", "check-head");
  const badge = node("span", "Pending", "badge");
  const body = node("div");
  const glyph = node("span", icon, "icon");
  glyph.setAttribute("aria-hidden", "true");
  head.append(glyph, node("h3", title), badge);
  card.append(head, body);
  document.querySelector("#checks").append(card);
  cards[id] = {badge, body};
}

function badge(element, label, tone = "") {
  element.className = tone ? `badge ${tone}` : "badge";
  element.textContent = label;
}

function clearDecision(title, detail) {
  decision.className = "decision";
  decision.replaceChildren(node("h3", title), node("p", detail));
}

function updatePreset(selected) {
  for (const button of presets) {
    button.setAttribute("aria-pressed", String(button.dataset.preset === selected));
  }
}

function loadPreset(id) {
  if (!configuration) return;
  const persona = configuration.personas[id];
  for (const key of ["business", "trade", "category", "website", "document"]) {
    fields.namedItem(key).value = persona[key];
  }
  fields.namedItem("file").value = "";
  updatePreset(id);
  error.hidden = true;
}

function handleEvent(event) {
  if (event.type === "started") {
    for (const id of event.checks) badge(cards[id].badge, "Checking", "running");
  } else if (event.type === "check") {
    const {result, elapsed_ms: elapsed} = event;
    const {badge: state, body} = cards[event.check];
    badge(state, labels[result.status], result.status);
    body.append(node("p", result.summary));
    const details = node("details");
    details.open = result.status !== "pass";
    details.append(
      node("summary", "View evidence"),
      node("p", `${result.source} · ${elapsed} ms`, "meta"),
      list(result.evidence),
    );
    body.append(details);
  } else if (event.type === "triage_started") {
    badge(cards.triage.badge, "Routing", "running");
    clearDecision("Preparing the decision", "The three parallel checks have returned.");
  } else if (event.type === "decision") {
    const result = event.result;
    const time = (event.elapsed_ms / 1000).toFixed(2);
    badge(cards.triage.badge, captions[result.lane], result.lane);
    badge(status, `Done · ${time} s`, result.lane);
    decision.className = `decision ${result.lane}`;
    decision.replaceChildren(
      node("h3", `${captions[result.lane]} · ${result.outcome}`),
      node("p", result.summary),
      node("p", result.source, "meta"),
      node("h4", "Decision evidence"), list(result.reasons),
      node("h4", "Next actions"), list(result.actions),
    );
    if (result.ai_note) decision.append(node("h4", "Underwriter note"), node("p", result.ai_note));
    if (result.draft) {
      decision.append(node("h4", "Refund / cancellation draft", "draft"), node("p", result.draft));
      if (navigator.clipboard) {
        const copy = node("button", "Copy draft", "copy");
        copy.type = "button";
        copy.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(result.draft);
            copy.textContent = "Copied";
          } catch {
            copy.textContent = "Select draft text to copy";
          }
        });
        decision.append(copy);
      }
    }
  }
}

for (const button of presets) button.addEventListener("click", () => loadPreset(button.dataset.preset));
form.addEventListener("input", () => updatePreset(""));
clearDecision("Awaiting application", "Run onboarding checks to generate a routing decision.");

run.disabled = true;
try {
  const response = await fetch("/api/presets");
  if (!response.ok) throw new Error("Unable to load demo presets.");
  configuration = await response.json();
  for (const [code, name] of Object.entries(configuration.categories)) {
    fields.namedItem("category").add(new Option(code === "other" ? name : `${code} · ${name}`, code));
  }
  loadPreset("green");
  run.disabled = false;
} catch (problem) {
  for (const button of presets) button.disabled = true;
  error.hidden = false;
  error.textContent = problem.message;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const submission = new FormData(form);
  if (!submission.get("file").name) submission.delete("file");
  for (const field of fields) field.disabled = true;
  for (const button of presets) button.disabled = true;
  error.hidden = true;
  badge(status, "In progress", "running");
  for (const card of Object.values(cards)) {
    badge(card.badge, "Pending");
    card.body.replaceChildren();
  }
  clearDecision("Running checks", "Document, verification and website checks are running in parallel.");
  try {
    const response = await fetch("/api/onboarding", {method: "POST", body: submission});
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === "string" ? data.detail : "Check the application fields and try again.");
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    let complete = false;
    while (true) {
      const {value, done} = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const update = JSON.parse(line);
        handleEvent(update);
        if (update.type === "decision") complete = true;
      }
    }
    if (!complete) throw new Error("The check stream ended early. Run the application again.");
  } catch (problem) {
    badge(status, "Run interrupted", "risk");
    for (const card of Object.values(cards)) {
      if (card.badge.classList.contains("running")) badge(card.badge, "Interrupted", "review");
    }
    clearDecision("Decision unavailable", "Review the application and rerun the checks.");
    error.hidden = false;
    error.textContent = problem.message;
  } finally {
    for (const field of fields) field.disabled = false;
    for (const button of presets) button.disabled = false;
  }
});
