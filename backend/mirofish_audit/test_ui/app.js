"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  settings: null, runs: [], jobs: [], runId: "", run: null, members: [], memberKey: "",
  decisions: [], total: 0, cursor: 0, index: 0, graph: null, version: 0,
  refreshing: false, loadingDecisions: false, verificationId: "", followJobId: "",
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

function renderSettings(settings) {
  state.settings = settings;
  $("provider").value = settings.provider || "gemini";
  $("orchestrator-model").value = settings.orchestrator_model || "";
  $("swarm-model").value = settings.swarm_model || "";
  $("llm-base-url").value = settings.llm_base_url || "";
  $("llm-api-key").value = "";
  $("key-status").textContent = settings.llm_api_key_set ? "Key saved." : settings.provider === "local" && settings.llm_base_url.replace(/\/$/, "") === "http://127.0.0.1:8081/v1" ? "No key required." : "No saved key.";
}

const controlPanels = [
  ["toggle-new-run", "new-run-panel"], ["toggle-settings", "settings-panel"], ["toggle-activity", "activity-panel"],
];
function openControlPanel(id) {
  for (const [, panelId] of controlPanels) $(panelId).open = panelId === id;
}
for (const [buttonId, panelId] of controlPanels) {
  $(buttonId).addEventListener("click", () => openControlPanel($(panelId).open ? "" : panelId));
  $(panelId).addEventListener("toggle", () => $(buttonId).setAttribute("aria-expanded", String($(panelId).open)));
}

function setView(mode) {
  const changed = document.body.dataset.view !== mode;
  document.body.dataset.view = mode;
  for (const button of document.querySelectorAll(".view-switcher button")) button.setAttribute("aria-pressed", String(button.dataset.view === mode));
  if (changed && state.graph) window.requestAnimationFrame(renderGraph);
}

function currentJob() {
  const followed = state.jobs.find((job) => job.id === state.followJobId);
  if (followed) return followed;
  return state.runId ? state.jobs.find((job) => job.run_id === state.runId) : state.jobs.find((job) => !terminalJobs.has(job.status));
}

function renderStatus() {
  const job = currentJob();
  const status = job?.status || state.run?.status || "ready";
  const labels = {
    ready: "Ready", queued: "Queued", preparing: "Preparing local runtime", planning: "Creating swarm",
    running: job?.round ? `Swarm step ${job.round} / ${job.total_rounds || "?"}` : "Preparing run",
    waiting_for_finality: "Finalizing on Solana", synthesizing: "Combining results",
    completed: "Completed", stopping: "Stopping", stopped: "Stopped", failed: "Failed",
    capture_failed: "Capture failed", interrupted: "Interrupted", recovered: "Recovered",
  };
  const statusText = labels[status] || status.replaceAll("_", " ");
  if ($("system-status").textContent !== statusText) $("system-status").textContent = statusText;
  $("system-status").title = job?.message || "";
  const error = job?.error || state.run?.error;
  $("run-error").hidden = !error;
  if ($("run-error").textContent !== (error || "")) $("run-error").textContent = error || "";
}

function renderDecisionTimeline() {
  const timeline = $("decision-timeline");
  const signature = state.decisions.map((decision) => decision.event_id).join(":");
  if (timeline.dataset.signature !== signature) {
    timeline.dataset.signature = signature;
    timeline.replaceChildren();
    for (const [index, decision] of state.decisions.entries()) {
      const label = decision.action === "SPAWN_SWARM" ? "Plan" : decision.action === "SYNTHESIZE" ? "Result" : String(index + 1);
      const button = element("button", label);
      button.type = "button";
      button.title = decision.decision_summary || `Decision ${index + 1}`;
      button.setAttribute("aria-label", `Open decision ${index + 1}: ${label}`);
      button.addEventListener("click", () => { state.index = index; renderDecision(); });
      timeline.append(button);
    }
  }
  for (const [index, button] of [...timeline.children].entries()) button.setAttribute("aria-pressed", String(index === state.index));
}

function renderJobs() {
  const target = $("jobs");
  target.replaceChildren();
  if (!state.jobs.length) { target.append(element("p", "No jobs yet.", "muted")); return; }
  for (const job of state.jobs) {
    const card = element("div", null, "job");
    const heading = element("strong", `${job.id.slice(0, 12)} · ${job.status}`);
    card.append(heading);
    if (job.total_rounds) card.append(element("p", `Step ${job.round ?? 0} / ${job.total_rounds}`));
    if (job.member_count !== undefined) card.append(element("p", `${job.member_count} swarm member${job.member_count === 1 ? "" : "s"}`));
    if (job.model_calls !== undefined) card.append(element("p", `${job.model_calls} model call${job.model_calls === 1 ? "" : "s"}`));
    if (job.message) card.append(element("p", job.message, "job-message"));
    if (job.error) card.append(element("p", job.error, "job-message"));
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
    select.add(new Option(`${name} · ${run.status} · ${run.run_id.slice(0, 8)}`, run.run_id));
  }
  select.value = state.runId;
  $("runs-empty").hidden = Boolean(state.runId);
  $("runs-empty").textContent = state.runs.length ? "Choose a run to inspect, or start a new swarm." : "No runs yet. Enter input to start a swarm.";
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
    renderStatus();
    const followed = state.jobs.find((job) => job.id === state.followJobId);
    if (followed?.run_id) {
      state.followJobId = "";
      await chooseRun(followed.run_id);
    } else if (chooseInitial && !state.runId && state.runs.length) await chooseRun(state.runs[0].run_id);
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
    $("runs-empty").hidden = false;
    state.members = [];
    openControlPanel("new-run-panel");
    renderStatus();
    return;
  }
  $("new-run-panel").open = false;
  const changed = runId !== state.runId;
  state.version += 1;
  state.runId = runId;
  if (changed) {
    if ($("result-split").classList.contains("no-graph")) setView("split");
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
  $("runs-empty").hidden = true;
  const modelText = [state.run.orchestrator_model, state.run.swarm_model].filter(Boolean).join(" / ");
  $("run-models").textContent = modelText;
  $("run-models").title = modelText;
  $("download-graph").href = runUrl("/graph?download=1");
  $("run-description").textContent = `${state.run.finalized_records ?? 0}/${state.run.records ?? 0} finalized`;
  $("final-result").hidden = !Object.hasOwn(state.run, "final_output");
  $("final-output").textContent = Object.hasOwn(state.run, "final_output") ? displayValue(state.run.final_output) : "";
  $("run-context-display").textContent = displayValue(runContext(state.run));
  fillMetadata($("run-metadata"), [
    ["Run ID", state.run.run_id || state.runId], ["Status", state.run.status],
    ["Orchestrator model", state.run.orchestrator_model], ["Swarm model", state.run.swarm_model],
    ["Swarm members", state.run.member_count], ["Planned steps", state.run.total_rounds],
    ["Recorded events", state.run.records], ["Finalized events", state.run.finalized_records],
    ["Pending events", state.run.pending_records], ["Created", state.run.created_at],
    ["Cluster genesis", state.run.genesis_hash], ["Run signer", state.run.signer], ["Error", state.run.error],
  ]);
  const memberSelect = $("member-select");
  memberSelect.replaceChildren();
  for (const member of state.members) memberSelect.add(new Option(`${member.name || `Member ${member.agent_id}`} · ${member.decision_count ?? 0} decision${member.decision_count === 1 ? "" : "s"}`, memberKey(member)));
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
  renderStatus();
}

function renderMember() {
  const member = selectedMember();
  fillMetadata($("member-details"), member ? [
    ["Role", member.role], ["Model", member.model],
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
  $("decision-member").textContent = selectedMember()?.name || "";
  renderDecisionTimeline();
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
  $("decision-title").textContent = decision.action === "SPAWN_SWARM" ? "Create swarm" : decision.action === "SYNTHESIZE" ? "Combine results" : `Step ${decision.round_num ?? "?"}`;
  fillMetadata($("decision-metadata"), [
    ["Timestamp", decision.timestamp], ["Sequence", decision.sequence], ["Model", decision.model],
  ]);
  $("decision-input-context").textContent = Object.hasOwn(decision, "input_context")
    ? displayValue(decision.input_context) : "Not recorded.";
  const outputOutcome = [...(decision.outcomes || [])].reverse().find((outcome) => outcome.result && typeof outcome.result === "object" && Object.hasOwn(outcome.result, "output"));
  $("decision-output").textContent = Object.hasOwn(decision, "output")
    ? displayValue(decision.output) : outputOutcome ? displayValue(outputOutcome.result.output) : "Not recorded.";
  const plan = decision.action === "SPAWN_SWARM" && decision.output && typeof decision.output === "object" && Array.isArray(decision.output.members) ? decision.output : null;
  $("plan-output").hidden = !plan;
  $("decision-output-section").hidden = Boolean(plan);
  $("plan-members").replaceChildren();
  if (plan) {
    const steps = state.run?.total_rounds ?? plan.rounds;
    $("plan-steps").textContent = `${plan.members.length} member${plan.members.length === 1 ? "" : "s"} · ${steps} step${steps === 1 ? "" : "s"}`;
    for (const member of plan.members) {
      const item = element("li");
      item.append(element("strong", member.name), element("p", member.persona || "No instructions recorded."));
      $("plan-members").append(item);
    }
  }
  $("decision-summary").textContent = decision.decision_summary || "Not recorded.";
  fillList($("selection-reasons"), decision.selection_reasons);
  $("decision-observations").hidden = !Array.isArray(decision.salient_observations) || !decision.salient_observations.length;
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
  $("graph-description").textContent = all.length > shown.length ? `${shown.length} / ${all.length} decisions (all in export).` : `${all.length} decision${all.length === 1 ? "" : "s"}`;
  const error = currentJob()?.error || state.run?.error;
  const noGraph = !shown.length && Boolean(error);
  $("graph-panel").hidden = noGraph;
  $("result-split").classList.toggle("no-graph", noGraph);
  for (const button of document.querySelectorAll(".view-switcher button")) button.disabled = noGraph && button.dataset.view !== "workbench";
  if (noGraph && document.body.dataset.view !== "workbench") setView("workbench");
  if (!shown.length) { container.append(element("p", "No decisions recorded.", "muted")); return; }
  const keys = [...new Set(shown.map(memberKey))];
  const rounds = [...new Set(shown.map((node) => node.round_num ?? 0))].sort((a, b) => a - b);
  const available = container.clientWidth || 620;
  const labelWidth = available < 480 ? 125 : 170;
  const plotStart = labelWidth + 24;
  const laneWidth = Math.max(68, Math.min(140, (available - plotStart - 28) / Math.max(rounds.length - 1, 1)));
  const width = Math.max(available, plotStart + (rounds.length - 1) * laneWidth + 28);
  const height = Math.max(150, 65 + keys.length * 78);
  const svg = svgElement("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": "Decisions by member and step" });
  for (const [column, round] of rounds.entries()) svg.append(svgElement("text", { x: plotStart + column * laneWidth, y: 23, class: "graph-label", "text-anchor": "middle" }, `Step ${round}`));
  const positions = new Map();
  for (const [row, key] of keys.entries()) {
    const y = 62 + row * 78;
    const member = state.members.find((candidate) => memberKey(candidate) === key);
    const name = member?.name || `Member ${key.split(":").at(-1)}`;
    const label = svgElement("text", { x: 0, y: y + 4, class: "graph-label" }, name.length > 20 ? name.slice(0, 19) + "…" : name);
    label.append(svgElement("title", {}, name));
    svg.append(label);
    svg.append(svgElement("line", { x1: labelWidth, y1: y, x2: width - 15, y2: y, class: "graph-lane" }));
    let previous = null;
    const offsets = new Map();
    const members = shown.filter((node) => memberKey(node) === key);
    for (const node of members) {
      const round = node.round_num ?? 0;
      const offset = offsets.get(round) || 0;
      offsets.set(round, offset + 1);
      const x = plotStart + rounds.indexOf(round) * laneWidth + Math.min(offset, 5) * 19;
      const pointY = y + (offset > 5 ? 18 * Math.floor(offset / 6) : 0);
      positions.set(node.event_id || node.id, { x, y: pointY });
      if (previous) svg.append(svgElement("line", { x1: previous.x, y1: previous.y, x2: x, y2: pointY, class: "graph-link" }));
      const point = svgElement("g", { transform: `translate(${x} ${pointY})`, class: "graph-node", tabindex: 0, role: "button", "aria-label": `${member?.name || key}, step ${round}`, "data-event-id": node.event_id || node.id });
      point.append(svgElement("title", {}, `${node.action || "Decision"}: ${node.decision_summary || ""}`));
      point.append(svgElement("circle", { r: 22, class: "graph-hit" }));
      point.append(svgElement("circle", { r: 7, class: "graph-point" }));
      const inspect = () => { setView("split"); chooseMember(key, node.event_id || node.id).catch((error) => showNotice(errorMessage(error), true)); };
      point.addEventListener("click", inspect);
      point.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspect(); } });
      svg.append(point);
      previous = { x, y: pointY };
    }
  }
  const inputLinks = (state.graph?.edges || []).filter((edge) => edge.type === "context_input" && positions.has(edge.source) && positions.has(edge.target)).slice(0, 120);
  for (const edge of inputLinks) {
    const source = positions.get(edge.source), target = positions.get(edge.target);
    const middle = (source.x + target.x) / 2;
    const path = svgElement("path", { d: `M${source.x},${source.y} C${middle},${source.y} ${middle},${target.y} ${target.x},${target.y}`, class: "graph-context", "data-source": edge.source, "data-target": edge.target });
    path.append(svgElement("title", {}, "Output supplied as input"));
    svg.insertBefore(path, svg.firstChild);
  }
  if (inputLinks.length) $("graph-description").textContent += ` · ${inputLinks.length} input link${inputLinks.length === 1 ? "" : "s"} shown`;
  container.append(svg);
  highlightGraph();
}

function highlightGraph() {
  const decision = selectedDecision();
  const id = decision?.event_id;
  $("graph-selected-summary").textContent = decision?.decision_summary || "Choose a node to inspect its decision.";
  for (const edge of document.querySelectorAll(".graph-context")) edge.classList.toggle("related", edge.dataset.target === id || edge.dataset.source === id);
  for (const node of document.querySelectorAll(".graph-node")) {
    const selected = node.dataset.eventId === id;
    node.classList.toggle("selected", selected);
    node.setAttribute("aria-pressed", String(selected));
  }
}

async function refreshModels() {
  $("refresh-models").disabled = true;
  $("model-options").replaceChildren();
  $("model-status").hidden = false;
  $("model-status").textContent = "Loading models…";
  try {
    const data = await api("/api/models", { method: "POST", body: {} });
    for (const model of data.models || []) $("model-options").append(new Option(model.id, model.id));
    $("model-status").textContent = data.models?.length ? `${data.models.length} model${data.models.length === 1 ? "" : "s"} available.` : "No models returned. Enter a model ID.";
  } catch (error) { $("model-status").textContent = errorMessage(error); }
  finally { $("refresh-models").disabled = false; }
}

for (const button of document.querySelectorAll(".view-switcher button")) button.addEventListener("click", () => setView(button.dataset.view));
$("provider").addEventListener("change", () => {
  const provider = $("provider").value;
  if (provider === "gemini") $("llm-base-url").value = "https://generativelanguage.googleapis.com/v1beta/openai/";
  else if (provider === "local") $("llm-base-url").value = "http://127.0.0.1:8081/v1";
  else $("llm-base-url").value = "";
  $("llm-api-key").value = "";
  $("orchestrator-model").value = "";
  $("swarm-model").value = "";
  $("model-options").replaceChildren();
  $("model-status").hidden = true;
  $("key-status").textContent = "Save settings for this provider.";
});

$("settings-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  if (button) button.disabled = true;
  try {
    const data = await api("/api/settings", { method: "POST", body: {
      provider: $("provider").value, llm_base_url: $("llm-base-url").value.trim(),
      orchestrator_model: $("orchestrator-model").value.trim(), swarm_model: $("swarm-model").value.trim(),
      llm_api_key: $("llm-api-key").value,
    } });
    renderSettings(data.settings);
    showNotice("Settings saved.");
    if (data.settings.llm_api_key_set || data.settings.provider === "local") await refreshModels();
  } catch (error) { showNotice(errorMessage(error), true); }
  finally { if (button) button.disabled = false; }
});

$("refresh-models").addEventListener("click", () => {
  if ($("provider").value !== state.settings?.provider || $("llm-base-url").value.trim() !== state.settings?.llm_base_url || $("llm-api-key").value) {
    $("model-status").hidden = false;
    $("model-status").textContent = "Save settings before refreshing models.";
    return;
  }
  refreshModels();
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
    const data = await api("/api/runs", { method: "POST", body: {
      context: contextValue($("run-context-input").value),
    } });
    state.followJobId = data.job.id;
    $("new-run-panel").open = false;
    showNotice("");
    await refreshRuns();
  } catch (error) { showNotice(errorMessage(error), true); }
  finally { $("start-run").disabled = false; }
});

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
  try {
    renderSettings((await api("/api/settings")).settings);
    if (!state.settings.llm_api_key_set && state.settings.provider !== "local") openControlPanel("settings-panel");
  }
  catch (error) { showNotice(errorMessage(error), true); }
  try { await refreshRuns({ chooseInitial: true }); }
  catch (error) { showNotice(errorMessage(error), true); }
  window.setInterval(() => refreshRuns().catch((error) => showNotice(errorMessage(error), true)), 3000);
}

initialize();
