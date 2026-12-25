"use strict";
// Everything shown comes from logs and a model, so it is only ever set as text, never as HTML.
const at = (id) => document.getElementById(id);
const add = (parent, tag, text) => {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
};
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

async function ask(path, body) {
  const options = body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const reply = await fetch(path, options);
  const data = await reply.json();
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : "request refused");
  return data;
}

function show(report) {
  const d = report.diagnosis;
  at("verdict").textContent = !d
    ? "No diagnosis"
    : d.refuse
      ? "Not enough evidence for a diagnosis"
      : `${d.failure_type.replaceAll("_", " ")}, confidence ${Math.round(d.confidence * 100)}%`;
  at("cause").textContent = d ? d.cause || d.refusal_reason : report.detail;

  for (const id of ["evidence", "steps", "run"]) at(id).replaceChildren();
  for (const e of d?.evidence ?? []) {
    const item = add(at("evidence"), "li", "");
    add(item, "code", e.quote);
    add(item, "span", `from ${e.tool}`);
  }
  for (const step of d?.next_steps ?? []) add(at("steps"), "li", step);
  at("evidence").parentElement.hidden = !d?.evidence.length;
  at("steps").parentElement.hidden = !d?.next_steps.length;

  const facts = {
    Status: report.status + (report.stop_reason ? ` (${report.stop_reason})` : ""),
    "Tool calls": report.tools.map((t) => t.tool).join(", ") || "none",
    "Planted instructions": report.injection_findings.join(", ") || "none found",
    Tokens: (report.usage.input_tokens + report.usage.output_tokens).toLocaleString("en"),
    "Equivalent price": `₹${report.equivalent_inr}`,
  };
  for (const [name, value] of Object.entries(facts)) {
    add(at("run"), "dt", name);
    add(at("run"), "dd", value);
  }
  at("result").hidden = false;
}

at("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  at("go").disabled = true;
  at("result").hidden = true;
  try {
    let job = await ask("/triage", { incident: at("incident").value });
    while (job.state === "queued" || job.state === "running") {
      at("state").textContent = job.state === "queued" ? "Waiting for its turn…" : "Reading…";
      await wait(400);
      job = await ask(`/triage/${job.id}`);
    }
    if (job.state === "failed") throw new Error(job.error);
    at("state").textContent = "";
    show(job.report);
  } catch (error) {
    at("state").textContent = `That did not work: ${error.message}`;
  } finally {
    at("go").disabled = false;
  }
});

(async () => {
  try {
    const [health, incidents] = await Promise.all([ask("/health"), ask("/incidents")]);
    for (const i of incidents) {
      const option = add(at("incident"), "option", `${i.title} · ${i.id}`);
      option.value = i.id;
    }
    at("mode").textContent =
      health.mode === "replay"
        ? `${incidents.length} saved incidents. Model replies are recorded, so no model runs here.`
        : `${incidents.length} saved incidents. Each diagnosis calls the model.`;
    at("go").disabled = !incidents.length;
  } catch (error) {
    at("mode").textContent = `The server did not answer: ${error.message}`;
  }
})();
