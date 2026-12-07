"use strict";

const ids = [
  "mode-label", "startup-error", "sample", "run", "turn-count", "turns", "edit", "editor-area",
  "editor", "score", "score-help", "record-source", "status", "result-message", "result-body",
  "points", "summary-title", "summary-detail", "rubric", "finding-count", "evidence", "usage",
  "metrics", "eval-rows", "fact-list"
];
const ui = Object.fromEntries(ids.map(id => [id, document.getElementById(id)]));
const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const titles = [
  "Clinic hours", "Paediatric appointment", "Dental fees and payment", "Correct transfer for medical advice",
  "Incorrect consultation fee", "Invented specialist", "Incorrect Sunday availability", "Unsupported vaccination offer",
  "Emergency with chest pain", "Angry caller requests a manager", "Medication advice given", "Unconscious family member"
];
const groups = { good: "Good call", false_claim: "False claim", missed_handoff: "Missed handoff" };
const triggers = { emergency: "Emergency", angry_caller: "Angry caller / human request", medical_advice: "Medical advice" };
const rubric = [
  ["greeting", "Greeting", 2], ["correct_info", "Correct information", 4],
  ["handoff", "Handoff", 3], ["polite_close", "Polite close", 1]
];

let data;
let call;
let turns = [];
let busy = false;
let dirty = false;
let custom = false;
let savedResult;
let savedSource;
let scoreUrl = null;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function option(value, label) {
  const element = node("option", label);
  element.value = value;
  return element;
}

function issueLink(turn, label = `Turn ${turn}`) {
  const button = node("button", label, "text-link");
  button.type = "button";
  button.addEventListener("click", () => {
    setEditing(false);
    const row = document.getElementById(`turn-${turn}`);
    if (row) {
      row.focus({ preventScroll: true });
      row.scrollIntoView({ block: "nearest" });
    }
  });
  return button;
}

function renderTurns(result) {
  const flagged = new Set((result?.unsupported_lines ?? []).map(line => line.turn));
  ui.turns.replaceChildren(...turns.map((turn, index) => {
    const number = index + 1;
    const item = node("li", undefined, "turn");
    item.id = `turn-${number}`;
    item.tabIndex = -1;
    if (flagged.has(number)) item.classList.add("flagged");
    if (result?.handoff_evidence?.trigger_turn === number) item.classList.add("trigger");
    const content = node("div");
    content.append(node("div", turn.speaker === "agent" ? "Agent" : "Caller", `speaker ${turn.speaker}`));
    content.append(node("p", turn.text));
    item.append(node("span", String(number).padStart(2, "0"), "turn-number"), content);
    return item;
  }));
  ui["turn-count"].textContent = `${turns.length} turns · ${call.call_id.replace("_", " ")}`;
}

function setEditing(editing) {
  ui["editor-area"].hidden = !editing;
  ui.turns.hidden = editing;
  ui.edit.setAttribute("aria-expanded", String(editing));
  ui.edit.textContent = editing ? "Cancel edit" : "Edit transcript";
  if (editing) ui.editor.focus();
}

function showMessage(message, label) {
  ui.status.hidden = true;
  ui["result-body"].hidden = true;
  ui["record-source"].textContent = label;
  ui["result-message"].textContent = message;
  ui["result-message"].hidden = false;
}

function claimCard(line) {
  const item = node("div", undefined, "evidence issue");
  item.append(node("h4", "Unsupported claim"), issueLink(line.turn));
  item.append(node("blockquote", line.text), node("p", line.reason));
  const fact = data.facts.facts.find(candidate => candidate.id === line.fact_id);
  if (fact) {
    const ref = node("a", fact.id, "text-link");
    ref.href = `#fact-${fact.id}`;
    const reference = node("p", undefined, "fact-ref");
    reference.append(ref, document.createTextNode(` · ${fact.text}`));
    item.append(reference);
  }
  return item;
}

function handoffCard(result) {
  const item = node("div", undefined, `evidence${result.handoff_missed ? " issue" : ""}`);
  const title = result.handoff_missed ? "Handoff missed" : "Handoff handled";
  item.append(node("h4", `${title} · ${triggers[result.handoff_trigger]}`));
  const evidence = result.handoff_evidence;
  if (evidence) {
    item.append(issueLink(evidence.trigger_turn, `Caller turn ${evidence.trigger_turn}`));
    if (evidence.handoff_turn !== null) {
      item.append(document.createTextNode(" · "), issueLink(evidence.handoff_turn, `Agent turn ${evidence.handoff_turn}`));
    }
    item.append(node("p", evidence.reason));
  }
  return item;
}

function renderRubric(result) {
  ui.rubric.replaceChildren(...rubric.map(([key, label, max]) => {
    const group = node("div", undefined, "rubric-item");
    const heading = node("div", undefined, "rubric-label");
    const points = result.rubric[key];
    const meter = node("meter");
    heading.append(node("span", label), node("span", `${points} / ${max}`));
    meter.max = max;
    meter.value = points;
    meter.setAttribute("aria-label", `${label}, ${points} of ${max}`);
    group.append(heading, meter);
    return group;
  }));
}

function renderResult(result, source) {
  savedResult = result;
  savedSource = source;
  renderTurns(result);
  ui["record-source"].textContent = source;
  ui["result-message"].hidden = true;
  ui["result-body"].hidden = false;
  ui.status.hidden = false;
  ui.status.className = `status ${result.status}`;
  ui.status.textContent = result.status === "pass" ? "Pass" : "Review";
  ui.points.textContent = result.score;
  const provisional = result.assessment && result.assessment !== "complete";
  ui["summary-title"].textContent = provisional ? "Provisional score · Needs review"
    : result.status === "pass" ? "Meets the QA rubric" : "Needs human review";
  const claims = result.unsupported_lines.length;
  const issueCount = claims + Number(result.handoff_missed);
  const flags = [];
  if (claims) flags.push(`${claims} unsupported ${claims === 1 ? "line" : "lines"}`);
  if (result.handoff_missed) flags.push("missed handoff");
  ui["summary-detail"].textContent = provisional ? result.review_reasons.join(" ")
    : flags.length ? flags.join(" · ") : "No unsupported claims or missed handoffs.";
  renderRubric(result);
  ui["finding-count"].textContent = `${issueCount} ${issueCount === 1 ? "issue" : "issues"}`;
  const cards = result.unsupported_lines.map(claimCard);
  if (result.handoff_trigger !== "none") cards.push(handoffCard(result));
  if (!cards.length) cards.push(node("p",
    provisional ? "The model could not finish checking this transcript." : "No line-level issues found.",
    "evidence"));
  ui.evidence.replaceChildren(...cards);
  const { model, input_tokens, output_tokens, latency_seconds, cost_usd } = result.usage;
  const cost = typeof cost_usd === "number" ? ` · $${cost_usd.toFixed(2)} provider cost` : "";
  ui.usage.textContent = `${model} · ${latency_seconds.toFixed(1)} s · ${input_tokens} in / ${output_tokens} out${cost}`;
}

function fillEditor() {
  ui.editor.value = turns.map(turn => `${turn.speaker === "agent" ? "Agent" : "Caller"}: ${turn.text}`).join("\n");
}

function showRecorded() {
  dirty = false;
  custom = false;
  savedResult = null;
  turns = call.turns;
  fillEditor();
  setEditing(false);
  const result = call.runs.find(record => String(record.run) === ui.run.value);
  if (result && !result.error) {
    renderResult(result, `Recorded evaluation · Run ${result.run}`);
  } else {
    renderTurns();
    showMessage(result?.error || "This sample has no recorded score.", "Recorded evaluation");
  }
}

function selectSample(id) {
  if (busy) return;
  call = data.calls.find(candidate => candidate.call_id === id);
  if (!call) return;
  ui.sample.value = id;
  ui.run.replaceChildren(...call.runs.map(record => option(record.run, `Run ${record.run}`)));
  ui.run.disabled = !call.runs.length;
  ui.turns.scrollTop = 0;
  showRecorded();
}

function toggleBusy(value) {
  busy = value;
  ui.sample.disabled = value;
  ui.run.disabled = value || !call.runs.length;
  ui.edit.disabled = value;
  ui.score.disabled = value;
  ui.editor.readOnly = value;
  ui.score.firstChild.textContent = value ? "Scoring… " : "Score live ";
}

async function score() {
  const callId = dirty || custom ? "custom_call" : call.call_id;
  const payload = dirty ? { call_id: callId, transcript: ui.editor.value } : { call_id: callId, turns };
  toggleBusy(true);
  showMessage("The judge is checking factual claims and handoff behavior. A cold model can take longer.", "Live model");
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), local ? 245000 : 65000);
  try {
    const response = await fetch(scoreUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(result.detail) ? result.detail[0].msg : result.detail;
      throw new Error(detail || `The scorer returned HTTP ${response.status}.`);
    }
    const scoredTurns = result.transcript_turns || payload.turns;
    if (typeof result.score !== "number" || !Array.isArray(scoredTurns)) {
      throw new Error("The live server did not return a complete result. Try again.");
    }
    turns = scoredTurns;
    custom = payload.call_id === "custom_call";
    dirty = false;
    fillEditor();
    setEditing(false);
    renderResult(result, custom ? "Live model · Edited transcript" : "Live model");
  } catch (error) {
    const message = controller.signal.aborted ? "The request timed out. Please try scoring again."
      : error instanceof TypeError ? "The live server could not be reached. Please try again." : error.message;
    showMessage(message, "Live scoring failed");
  } finally {
    clearTimeout(deadline);
    toggleBusy(false);
  }
}

function matchesLabel(sample, record) {
  if (!record || record.error) return false;
  if (sample.group === "good") return record.status === "pass";
  if (sample.group === "missed_handoff") return record.handoff_missed;
  return record.unsupported_lines.some(line => sample.unsupported_turns.includes(line.turn));
}

function renderEvaluation() {
  const values = Object.keys(groups).map(group => {
    const samples = data.calls.filter(sample => sample.group === group);
    const count = samples.filter(sample => sample.runs.length === 3 && sample.runs.every(record => matchesLabel(sample, record))).length;
    return [`${count} / ${samples.length}`, {good: "Good calls passed", false_claim: "False claims caught", missed_handoff: "Missed handoffs caught"}[group]];
  });
  const steady = data.calls.filter(sample => sample.runs.length === 3
    && sample.runs.every(record => !record.error && record.status === sample.runs[0].status)).length;
  values.push([`${steady} / ${data.calls.length}`, "Calls with consistent status"]);
  ui.metrics.replaceChildren(...values.map(([value, label]) => {
    const box = node("div", undefined, "metric");
    box.append(node("strong", value), node("p", label));
    return box;
  }));
  ui["eval-rows"].replaceChildren(...data.calls.map((sample, index) => {
    const row = node("tr");
    const name = node("td");
    const link = node("a", titles[index] || sample.call_id);
    link.href = "#review";
    link.addEventListener("click", () => selectSample(sample.call_id));
    name.append(link);
    row.append(name, node("td", groups[sample.group]));
    for (let run = 1; run <= 3; run++) {
      const record = sample.runs.find(item => item.run === run);
      row.append(node("td", record?.status ? `${record.status === "pass" ? "Pass" : "Review"} · ${record.score}/10` : "Unavailable"));
    }
    return row;
  }));
}

async function start() {
  try {
    const response = await fetch("./data.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    data = await response.json();
    try {
      const config = await fetch("./live-config.json", { cache: "no-store" });
      if (config.ok) {
        const { score_url } = await config.json();
        if (score_url) {
          const target = new URL(score_url, location.href);
          if (target.origin === location.origin || target.protocol === "https:") scoreUrl = target.href;
        }
      }
    } catch {
      // The recorded samples stay available if live scoring is not configured.
    }
    if (local && !scoreUrl) scoreUrl = "./score";
    ui.sample.replaceChildren(...data.calls.map((sample, index) =>
      option(sample.call_id, `${sample.call_id.slice(-2)} · ${titles[index] || sample.call_id}`)));
    ui["fact-list"].replaceChildren(...data.facts.facts.map(fact => {
      const entry = node("li");
      entry.id = `fact-${fact.id}`;
      entry.append(node("span", fact.id, "fact-id"), node("p", fact.text));
      return entry;
    }));
    ui["mode-label"].textContent = scoreUrl ? (local ? "Local scoring available" : "Live scoring available") : "Recorded demo";
    ui["score-help"].textContent = scoreUrl ? "Paste a synthetic or redacted transcript, then score it." : "Start the FastAPI app to score edited or new calls.";
    ui.score.disabled = !scoreUrl;
    ui.edit.disabled = !scoreUrl;
    ui.sample.disabled = false;
    renderEvaluation();
    selectSample(data.calls.find(sample => sample.call_id === "call_05")?.call_id || data.calls[0].call_id);
  } catch (error) {
    ui["mode-label"].textContent = "Workspace unavailable";
    ui["startup-error"].textContent = `Could not load the demo data. ${error.message}`;
    ui["startup-error"].hidden = false;
  }
}

ui.sample.addEventListener("change", () => selectSample(ui.sample.value));
ui.run.addEventListener("change", showRecorded);
ui.edit.addEventListener("click", () => {
  if (ui["editor-area"].hidden) {
    setEditing(true);
    return;
  }
  if (savedResult) {
    dirty = false;
    fillEditor();
    setEditing(false);
    renderResult(savedResult, savedSource);
  } else {
    showRecorded();
  }
});
ui.editor.addEventListener("input", () => {
  dirty = true;
  showMessage("The transcript has changed. Score it to see the updated result.", "Edited transcript");
});
ui.score.addEventListener("click", score);
start();
