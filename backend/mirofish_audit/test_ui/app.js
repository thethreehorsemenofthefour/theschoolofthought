"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  settings: null, runs: [], jobs: [], runId: "", run: null, members: [], memberKey: "",
  decisions: [], total: 0, cursor: 0, index: 0, graph: null, version: 0,
  refreshing: false, loadingDecisions: false, verificationId: "",
};
const terminalJobs = new Set(["completed", "failed", "stopped", "cancelled", "interrupted"]);

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function showNotice(message, error = false) {
  $("notice").textContent = message;
  $("notice").classList.toggle("error", error);
  $("notice").hidden = !message;
}

function errorMessage(error) { return error instanceof Error ? error.message : String(error); }
function pretty(value) { return JSON.stringify(value ?? null, null, 2); }
function memberKey(member) { return `${member.platform || "swarm"}:${member.agent_id}`; }
function contextValue(text) {
  try { return JSON.parse(text); } catch { return text; }
}
function displayValue(value) { return typeof value === "string" ? value : pretty(value); }
function runContext(run) {
  return Object.hasOwn(run, "context") ? run.context : run.topic ?? run.simulation_id ?? run.run_id;
}
function runLabel(run) { return displayValue(runContext(run)).replace(/\s+/g, " ").slice(0, 80); }
function selectedMember() { return state.members.find((member) => memberKey(member) === state.memberKey); }
function selectedDecision() { return state.decisions[state.index]; }
function runUrl(suffix = "") { return `/api/runs/${encodeURIComponent(state.runId)}${suffix}`; }

async function api(path, options = {}) {
  const request = { ...options, headers: { ...(options.headers || {}) } };
  if (options.body !== undefined) {
    request.headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, request);
  let data;
  try { data = await response.json(); } catch { throw new Error(`Request failed (${response.status}); the server returned no JSON.`); }
  if (!response.ok || data.error) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

function fillMetadata(container, entries) {
  container.replaceChildren();
  for (const [label, value] of entries) {
    if (value === undefined || value === null || value === "") continue;
    container.append(element("dt", label), element("dd", typeof value === "object" ? pretty(value) : value));
  }
}

function fillList(container, items, empty = "None recorded.") {
  container.replaceChildren();
  for (const item of Array.isArray(items) && items.length ? items : [empty]) container.append(element("li", item));
}

function addMemberEditor(name = "", persona = "", context = "") {
  const row = element("div", null, "member-editor-row");
  const nameLabel = element("label", "Name");
  const nameInput = document.createElement("input");
  nameInput.className = "editor-name";
  nameInput.value = name;
  nameInput.required = true;
  nameLabel.append(nameInput);
  const personaLabel = element("label", "Instructions");
  const personaInput = document.createElement("textarea");
  personaInput.className = "editor-persona";
  personaInput.value = persona;
  personaInput.rows = 2;
  personaLabel.append(personaInput);
  const contextLabel = element("label", "Context (optional)");
  const contextInput = document.createElement("textarea");
  contextInput.className = "editor-context";
  contextInput.value = context;
  contextInput.rows = 2;
  contextLabel.append(contextInput);
  const remove = element("button", "Remove");
  remove.type = "button";
  remove.addEventListener("click", () => {
    if ($("member-editor").children.length === 1) { showNotice("At least one member is required.", true); return; }
    row.remove();
    updateMemberEditor();
  });
  row.append(nameLabel, personaLabel, contextLabel, remove);
  $("member-editor").append(row);
  updateMemberEditor();
}

function updateMemberEditor() {
  updateUsageEstimate();
}

function updateUsageEstimate() {
  const members = $("member-editor").children.length;
  const rounds = Number($("run-rounds").value);
  $("model-usage-estimate").textContent = $("run-mode").value === "demo"
    ? "Demo · 0 model calls"
    : Number.isInteger(rounds) && rounds >= 1
      ? `${members * rounds} model calls`
      : "";
}

function renderSettings(settings) {
  state.settings = settings;
  $("provider").value = settings.provider || "gemini";
  $("llm-model").value = settings.llm_model || "";
  $("llm-base-url").value = settings.llm_base_url || "";
  $("llm-api-key").value = "";
  $("allow-remote").checked = Boolean(settings.allow_remote_llm);
  $("solana-rpc-url").value = settings.solana_rpc_url || "http://127.0.0.1:8899";
  $("solana-keypair-path").value = settings.solana_keypair_path || ".local/solana/payer.json";
  $("key-status").textContent = settings.llm_api_key_set ? "Key saved." : "No saved key.";
}

function renderJobs() {
  const target = $("jobs");
  target.replaceChildren();
  if (!state.jobs.length) { target.append(element("p", "No jobs yet.", "muted")); return; }
  for (const job of state.jobs) {
    const card = element("div", null, "job");
    const heading = element("strong", `${job.id.slice(0, 12)} · ${job.status}`);
    card.append(heading);
    if (job.round !== undefined) card.append(element("p", `Step ${job.round} / ${job.total_rounds ?? "?"}`));
    if (job.message) card.append(element("p", job.message));
    if (job.error) card.append(element("p", job.error));
    const actions = element("div", null, "actions");
    if (job.run_id) {
      const inspect = element("button", "Inspect");
      inspect.type = "button";
      inspect.addEventListener("click", () => chooseRun(job.run_id).catch((error) => showNotice(errorMessage(error), true)));
      actions.append(inspect);
    }
    if (!terminalJobs.has(job.status)) {
      const stop = element("button", "Stop");
      stop.type = "button";
      stop.addEventListener("click", async () => {
        stop.disabled = true;
        try {
          await api(`/api/jobs/${encodeURIComponent(job.id)}/stop`, { method: "POST", body: {} });
          await refreshRuns();
        } catch (error) { showNotice(errorMessage(error), true); stop.disabled = false; }
      });
      actions.append(stop);
    }
    card.append(actions);
    target.append(card);
  }
}

function renderRunOptions() {
  const select = $("run-select");
  select.replaceChildren(new Option("Choose a run", ""));
  for (const run of state.runs) {
    const name = runLabel(run);
    select.add(new Option(`${name} · ${run.mode || "imported"} · ${run.status} · ${run.run_id.slice(0, 8)}`, run.run_id));
  }
  select.value = state.runId;
  $("runs-empty").hidden = state.runs.length > 0;
}

async function refreshRuns({ chooseInitial = false } = {}) {
  if (state.refreshing) return;
  state.refreshing = true;
  try {
    const data = await api("/api/runs");
    state.runs = data.runs || [];
    state.jobs = data.jobs || [];
    renderRunOptions();
    renderJobs();
    if (chooseInitial && !state.runId && state.runs.length) await chooseRun(state.runs[0].run_id);
    else if (state.runId) await refreshSelectedRun();
  } finally { state.refreshing = false; }
}

async function chooseRun(runId) {
  if (!runId) {
    state.version += 1;
    state.runId = "";
    state.run = null;
    $("run-overview").hidden = true;
    $("run-select").value = "";
    return;
  }
  const changed = runId !== state.runId;
  state.version += 1;
  state.runId = runId;
  if (changed) {
    state.memberKey = "";
    state.decisions = [];
    state.graph = null;
    state.index = 0;
    $("run-overview").hidden = true;
    $("verification-result").hidden = true;
  }
  $("run-select").value = runId;
  await refreshSelectedRun({ force: true });
  await loadGraph();
}

async function refreshSelectedRun({ force = false } = {}) {
  const version = state.version;
  const previousRecords = state.run?.records;
  const previousPublication = JSON.stringify([state.run?.finalized_records, state.run?.pending_records, state.run?.status]);
  const data = await api(runUrl());
  if (version !== state.version) return;
  state.run = data.run;
  const publicationChanged = previousPublication !== JSON.stringify([state.run.finalized_records, state.run.pending_records, state.run.status]);
  const publicationActive = ["running", "waiting_for_finality", "publication_pending", "stopping"].includes(state.run.status);
  state.members = data.members || [];
  $("run-overview").hidden = false;
  $("download-graph").href = runUrl("/graph?download=1");
  $("run-description").textContent = `${state.run.mode === "demo" ? "Demo (fixture data)" : state.run.mode === "model" ? "Model run" : "Imported run"} · ${state.run.status} · ${state.run.finalized_records ?? 0}/${state.run.records ?? 0} finalized`;
  $("run-context-display").textContent = displayValue(runContext(state.run));
  fillMetadata($("run-metadata"), [
    ["Run ID", state.run.run_id || state.runId], ["Status", state.run.status],
    ["Recorded events", state.run.records], ["Finalized events", state.run.finalized_records],
    ["Pending events", state.run.pending_records], ["Created", state.run.created_at],
    ["Cluster genesis", state.run.genesis_hash], ["Run signer", state.run.signer], ["Error", state.run.error],
  ]);
  const memberSelect = $("member-select");
  memberSelect.replaceChildren();
  for (const member of state.members) memberSelect.add(new Option(`${member.name || `Member ${member.agent_id}`} · ${member.decision_count ?? 0} decisions`, memberKey(member)));
  if (!state.members.some((member) => memberKey(member) === state.memberKey)) {
    state.memberKey = state.members[0] ? memberKey(state.members[0]) : "";
    state.decisions = [];
    state.index = 0;
    force = true;
  }
  memberSelect.value = state.memberKey;
  renderMember();
  if (state.memberKey && (force || previousRecords !== state.run.records || publicationChanged || publicationActive)) await loadDecisions({ preserve: true });
  else if (!state.memberKey) renderDecision();
  if (state.graph && (previousRecords !== state.run.records || publicationChanged)) await loadGraph();
}

function renderMember() {
  const member = selectedMember();
  fillMetadata($("member-details"), member ? [
    ["Instructions", member.persona || "None"],
    ["Context", Object.hasOwn(member, "context") ? displayValue(member.context) : null],
    ["Decisions", member.decision_count ?? 0], ["Outcomes", member.outcome_count ?? 0],
    ["Failures", member.failure_count || null], ["Unknown outcomes", member.unknown_outcome_count || null],
  ] : [["Members", "No members recorded yet."]]);
  $("member-json").textContent = pretty(member || {});
}

async function chooseMember(key, eventId) {
  state.memberKey = key;
  state.version += 1;
  state.decisions = [];
  state.index = 0;
  $("member-select").value = key;
  renderMember();
  renderDecision();
  await loadDecisions({ eventId });
}

async function loadDecisions({ append = false, preserve = false, eventId } = {}) {
  const member = selectedMember();
  if (!member) { renderDecision(); return; }
  const version = state.version;
  const desiredId = eventId || (preserve ? selectedDecision()?.event_id : null);
  const cursor = append ? state.cursor : 0;
  const query = new URLSearchParams({ agent_id: member.agent_id, cursor, limit: 1000 });
  if (member.platform) query.set("platform", member.platform);
  const data = await api(runUrl(`/decisions?${query}`));
  if (version !== state.version) return;
  if (append) {
    const known = new Set(state.decisions.map((decision) => decision.event_id));
    state.decisions.push(...(data.decisions || []).filter((decision) => !known.has(decision.event_id)));
  } else state.decisions = data.decisions || [];
  state.total = data.total ?? state.decisions.length;
  state.cursor = data.next_cursor ?? state.decisions.at(-1)?.sequence ?? cursor;
  const preserved = desiredId ? state.decisions.findIndex((decision) => decision.event_id === desiredId) : -1;
  if (preserved >= 0) state.index = preserved;
  else if (!append) state.index = Math.min(state.index, Math.max(0, state.decisions.length - 1));
  if (desiredId && preserved < 0 && state.decisions.length < state.total && state.cursor > cursor) {
    await loadDecisions({ append: true, eventId: desiredId });
    return;
  }
  renderDecision();
}

function renderReceipts(target, receipts) {
  target.replaceChildren();
  if (!receipts?.length) { target.append(element("p", "No receipts yet.", "muted")); return; }
  for (const receipt of receipts) {
    const row = element("dl", null, "receipt");
    fillMetadata(row, [["State", receipt.state || receipt.status], ["Signature", receipt.signature], ["Slot", receipt.slot], ["Batch", receipt.batch_id]]);
    row.classList.add("metadata");
    target.append(row);
  }
}

function renderDecision() {
  const decision = selectedDecision();
  const length = state.decisions.length;
  $("step-position").textContent = length ? `${state.index + 1} / ${state.total}${state.total > length ? ` (${length} loaded)` : ""}` : "No decisions";
  $("first-decision").disabled = !length || state.index === 0;
  $("previous-decision").disabled = !length || state.index === 0;
  $("next-decision").disabled = !length || (state.index >= length - 1 && length >= state.total);
  $("last-decision").disabled = !length || (state.index >= length - 1 && length >= state.total);
  $("load-more").hidden = !length || length >= state.total;
  $("decision-empty").hidden = Boolean(decision);
  $("decision-content").hidden = !decision;
  $("decision-empty").textContent = state.memberKey ? "No decisions yet." : "Choose a member.";
  if (!decision) { highlightGraph(); return; }
  $("decision-title").textContent = `Step ${decision.round_num ?? "?"}`;
  fillMetadata($("decision-metadata"), [
    ["Timestamp", decision.timestamp], ["Sequence", decision.sequence],
  ]);
  $("decision-input-context").textContent = Object.hasOwn(decision, "input_context")
    ? displayValue(decision.input_context) : "Not recorded.";
  const outputOutcome = [...(decision.outcomes || [])].reverse().find((outcome) => outcome.result && typeof outcome.result === "object" && Object.hasOwn(outcome.result, "output"));
  $("decision-output").textContent = Object.hasOwn(decision, "output")
    ? displayValue(decision.output) : outputOutcome ? displayValue(outputOutcome.result.output) : "Not recorded.";
  $("decision-summary").textContent = decision.decision_summary || "Not recorded.";
  fillList($("selection-reasons"), decision.selection_reasons);
  fillList($("salient-observations"), decision.salient_observations);
  $("action-arguments").textContent = pretty(decision.action_args || {});
  const outcomes = $("decision-outcomes");
  outcomes.replaceChildren();
  if (!decision.outcomes?.length) outcomes.append(element("p", "No outcome yet.", "muted"));
  for (const outcome of decision.outcomes || []) {
    const wrapper = element("div", null, "outcome");
    wrapper.append(element("strong", outcome.kind === "outcome_unknown" ? "Outcome unknown" : outcome.success === false ? "Action failed" : outcome.success === true ? "Action completed" : "Recorded outcome"));
    wrapper.append(element("pre", pretty(outcome)));
    outcomes.append(wrapper);
  }
  renderReceipts($("decision-receipts"), decision.publication_receipts);
  $("raw-decision").textContent = pretty(decision);
  if (state.verificationId !== decision.event_id) $("verification-result").hidden = true;
  $("verify-decision").disabled = false;
  highlightGraph();
}

async function stepDecision(direction) {
  if (state.loadingDecisions || !state.decisions.length) return;
  if (direction === "first") state.index = 0;
  else if (direction === "previous") state.index = Math.max(0, state.index - 1);
  else if (direction === "next") {
    if (state.index + 1 >= state.decisions.length && state.decisions.length < state.total) {
      state.loadingDecisions = true;
      try { await loadDecisions({ append: true }); } finally { state.loadingDecisions = false; }
    }
    state.index = Math.min(state.decisions.length - 1, state.index + 1);
  } else if (direction === "last") {
    state.loadingDecisions = true;
    try {
      while (state.decisions.length < state.total) {
        const before = state.decisions.length;
        await loadDecisions({ append: true });
        if (state.decisions.length === before) break;
      }
    } finally { state.loadingDecisions = false; }
    state.index = Math.max(0, state.decisions.length - 1);
  }
  renderDecision();
}

function svgElement(tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  if (text !== undefined) node.textContent = text;
  return node;
}

async function loadGraph() {
  if (!state.runId) return;
  const version = state.version;
  const graph = await api(runUrl("/graph"));
  if (version !== state.version) return;
  state.graph = graph;
  renderGraph();
}

function renderGraph() {
  const container = $("graph-container");
  container.replaceChildren();
  const all = (state.graph?.nodes || []).filter((node) => node.kind === "decision" || node.type === "decision").sort((a, b) => a.sequence - b.sequence);
  const shown = all.slice(0, 250);
  $("graph-description").textContent = all.length > shown.length ? `${shown.length} / ${all.length} decisions (all in export).` : `${all.length} decisions`;
  if (!shown.length) { container.append(element("p", "No decisions yet.", "muted")); return; }
  const keys = [...new Set(shown.map(memberKey))];
  const rounds = [...new Set(shown.map((node) => node.round_num ?? 0))].sort((a, b) => a - b);
  const laneWidth = 170;
  const width = Math.max(620, 210 + rounds.length * laneWidth);
  const height = Math.max(150, 65 + keys.length * 78);
  const svg = svgElement("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": "Decisions by member and step" });
  for (const [column, round] of rounds.entries()) svg.append(svgElement("text", { x: 210 + column * laneWidth, y: 23, class: "graph-label", "text-anchor": "middle" }, `Step ${round}`));
  for (const [row, key] of keys.entries()) {
    const y = 62 + row * 78;
    const member = state.members.find((candidate) => memberKey(candidate) === key);
    svg.append(svgElement("text", { x: 9, y: y + 4, class: "graph-label" }, member?.name || `Member ${key.split(":").at(-1)}`));
    svg.append(svgElement("line", { x1: 185, y1: y, x2: width - 15, y2: y, class: "graph-lane" }));
    let previous = null;
    const offsets = new Map();
    const members = shown.filter((node) => memberKey(node) === key);
    for (const node of members) {
      const round = node.round_num ?? 0;
      const offset = offsets.get(round) || 0;
      offsets.set(round, offset + 1);
      const x = 210 + rounds.indexOf(round) * laneWidth + Math.min(offset, 5) * 19;
      const pointY = y + (offset > 5 ? 18 * Math.floor(offset / 6) : 0);
      if (previous) svg.append(svgElement("line", { x1: previous.x, y1: previous.y, x2: x, y2: pointY, class: "graph-link" }));
      const point = svgElement("g", { transform: `translate(${x} ${pointY})`, class: "graph-node", tabindex: 0, role: "button", "aria-label": `${member?.name || key}, step ${round}`, "data-event-id": node.event_id || node.id });
      point.append(svgElement("title", {}, `${node.action || "Decision"}: ${node.decision_summary || ""}`));
      point.append(svgElement("circle", { r: 22, class: "graph-hit" }));
      point.append(svgElement("circle", { r: 7, class: "graph-point" }));
      const inspect = () => chooseMember(key, node.event_id || node.id).catch((error) => showNotice(errorMessage(error), true));
      point.addEventListener("click", inspect);
      point.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspect(); } });
      svg.append(point);
      previous = { x, y: pointY };
    }
  }
  container.append(svg);
  highlightGraph();
}

function highlightGraph() {
  const id = selectedDecision()?.event_id;
  for (const node of document.querySelectorAll(".graph-node")) {
    const selected = node.dataset.eventId === id;
    node.classList.toggle("selected", selected);
    node.setAttribute("aria-pressed", String(selected));
  }
}

$("provider").addEventListener("change", () => {
  const provider = $("provider").value;
  if (provider === "gemini") $("llm-base-url").value = "https://generativelanguage.googleapis.com/v1beta/openai/";
  else if (provider === "local") $("llm-base-url").value = "http://127.0.0.1:11434/v1";
  $("llm-api-key").value = "";
  $("key-status").textContent = "Enter a key for this provider, or leave blank for a local server.";
});

$("settings-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  if (button) button.disabled = true;
  try {
    const data = await api("/api/settings", { method: "POST", body: {
      provider: $("provider").value, llm_base_url: $("llm-base-url").value.trim(), llm_model: $("llm-model").value.trim(),
      llm_api_key: $("llm-api-key").value, allow_remote_llm: $("allow-remote").checked,
      solana_rpc_url: $("solana-rpc-url").value.trim(), solana_keypair_path: $("solana-keypair-path").value.trim(),
    } });
    renderSettings(data.settings);
    showNotice("Settings saved.");
  } catch (error) { showNotice(errorMessage(error), true); }
  finally { if (button) button.disabled = false; }
});

$("check-solana").addEventListener("click", async () => {
  $("check-solana").disabled = true;
  $("solana-status").hidden = false;
  $("solana-status").textContent = "Checking…";
  try {
    const data = await api("/api/solana/check", { method: "POST", body: {} });
    $("solana-status").textContent = pretty(data.solana);
  } catch (error) { $("solana-status").textContent = errorMessage(error); }
  finally { $("check-solana").disabled = false; }
});

$("run-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("start-run").disabled = true;
  try {
    const members = [...$("member-editor").children].map((row) => {
      const member = { name: row.querySelector(".editor-name").value.trim(), persona: row.querySelector(".editor-persona").value };
      const context = row.querySelector(".editor-context").value;
      if (context !== "") member.context = contextValue(context);
      return member;
    });
    const data = await api("/api/runs", { method: "POST", body: {
      mode: $("run-mode").value, context: contextValue($("run-context-input").value), rounds: Number($("run-rounds").value), members,
    } });
    showNotice(`Run queued: ${data.job.id.slice(0, 12)}.`);
    await refreshRuns();
  } catch (error) { showNotice(errorMessage(error), true); }
  finally { $("start-run").disabled = false; }
});

$("add-member").addEventListener("click", () => addMemberEditor());
$("run-mode").addEventListener("change", updateUsageEstimate);
$("run-rounds").addEventListener("input", updateUsageEstimate);
$("refresh-runs").addEventListener("click", () => refreshRuns({ chooseInitial: true }).catch((error) => showNotice(errorMessage(error), true)));
$("run-select").addEventListener("change", (event) => chooseRun(event.target.value).catch((error) => showNotice(errorMessage(error), true)));
$("member-select").addEventListener("change", (event) => chooseMember(event.target.value).catch((error) => showNotice(errorMessage(error), true)));
$("refresh-graph").addEventListener("click", () => loadGraph().catch((error) => showNotice(errorMessage(error), true)));
for (const direction of ["first", "previous", "next", "last"]) $(direction + "-decision").addEventListener("click", () => stepDecision(direction).catch((error) => showNotice(errorMessage(error), true)));
$("load-more").addEventListener("click", () => loadDecisions({ append: true }).catch((error) => showNotice(errorMessage(error), true)));
$("verify-decision").addEventListener("click", async () => {
  const decision = selectedDecision();
  if (!decision) return;
  const version = state.version;
  $("verify-decision").disabled = true;
  state.verificationId = decision.event_id;
  $("verification-result").hidden = false;
  $("verification-result").textContent = "Verifying…";
  try {
    const data = await api(runUrl(`/verify/${encodeURIComponent(decision.event_id)}`));
    if (version === state.version && selectedDecision()?.event_id === decision.event_id) $("verification-result").textContent = pretty(data.verification);
  } catch (error) {
    if (version === state.version && selectedDecision()?.event_id === decision.event_id) $("verification-result").textContent = errorMessage(error);
  } finally { if (version === state.version) $("verify-decision").disabled = false; }
});
document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.target.closest?.("input, textarea, select, pre, [contenteditable=true]")) return;
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    if (!state.decisions.length) return;
    event.preventDefault();
    stepDecision(event.key === "ArrowLeft" ? "previous" : "next").catch((error) => showNotice(errorMessage(error), true));
  }
});

async function initialize() {
  addMemberEditor("Alex", "Consider practical options and explain your recommendation.");
  addMemberEditor("Blair", "Challenge assumptions and identify risks.");
  addMemberEditor("Casey", "Compare tradeoffs and remaining uncertainties.");
  try { renderSettings((await api("/api/settings")).settings); }
  catch (error) { showNotice(errorMessage(error), true); }
  try { await refreshRuns({ chooseInitial: true }); }
  catch (error) { showNotice(errorMessage(error), true); }
  window.setInterval(() => refreshRuns().catch((error) => showNotice(errorMessage(error), true)), 3000);
}

initialize();
