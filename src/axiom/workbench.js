const inspector = document.querySelector("#wb-evidence");
const operationButtons = Array.from(document.querySelectorAll("[data-operation]"));
const monitor = document.querySelector("#wb-job[data-run]");

document.addEventListener("click", (event) => {
  const control = event.target.closest("button[data-evidence]");
  if (!control || !inspector) return;
  const template = document.getElementById(control.dataset.evidence);
  if (!template) return;
  document.querySelectorAll("button[data-evidence][aria-pressed]").forEach((button) => {
    button.removeAttribute("aria-pressed");
  });
  control.setAttribute("aria-pressed", "true");
  inspector.replaceChildren(template.content.cloneNode(true));
  inspector.closest(".wb-inspector").scrollTop = 0;
  inspector.focus({ preventScroll: true });
  if (window.innerWidth <= 850) inspector.scrollIntoView({ block: "nearest" });
});

async function request(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? "The server refused the request.");
  return data;
}

operationButtons.forEach((button) => {
  button.addEventListener("click", async () => {
    operationButtons.forEach((item) => { item.disabled = true; });
    const operation = button.dataset.operation;
    const status = document.querySelector("#wb-job");
    const message = document.createElement("p");
    message.setAttribute("role", "status");
    message.textContent = "Starting local execution…";
    status.prepend(message);
    try {
      const job = await request("/workbench/run", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Axiom-Workbench": "1" },
        body: JSON.stringify({ operation, objective: "transport" }),
      });
      const destination = operation === "live" ? "/live?stage=trace" : "/demo?stage=controller";
      location.assign(destination + "&run=" + encodeURIComponent(job.id));
    } catch (error) {
      message.textContent = error.message;
      message.setAttribute("role", "alert");
      operationButtons.forEach((item) => { item.disabled = false; });
    }
  });
});

function describe(event) {
  const names = {
    availability: "Checked runtime prerequisites",
    preflight: "Preflight",
    graph_validation: "Validated reviewed graph path",
    graph_selection: "Model selected the reviewed route",
    model_invocation: "Invoking local model",
    model_response: "Structured response received",
    model_failure: "Model attempt failed",
    tool_invocation: "Executing tool",
    tool_result: "Tool returned",
    verification: "Verification returned",
    controller_assessment: "Controller assessed evidence",
    controller_decision: "Controller decided on finish",
    principal_failure: "Principal investigation failed",
    negative_control: "Negative control resolved",
  };
  const detail = event.payload.slot ?? event.payload.tool ?? event.payload.status ?? event.payload.disposition;
  return [names[event.kind] ?? event.kind.replaceAll("_", " "), detail?.replaceAll("_", " ")].filter(Boolean).join(" · ");
}

if (monitor?.dataset.status === "running") {
  const heading = monitor.querySelector("h3");
  const list = monitor.querySelector(".wb-events");
  let displayed = 0;
  async function update() {
    try {
      const job = await request("/workbench/run?id=" + encodeURIComponent(monitor.dataset.run));
      for (const event of job.events.slice(displayed)) {
        const item = document.createElement("li");
        const disclosure = document.createElement("details");
        const label = document.createElement("summary");
        const data = document.createElement("pre");
        label.textContent = describe(event);
        data.textContent = JSON.stringify(event.payload, null, 2);
        disclosure.append(label, data);
        item.append(disclosure);
        list.append(item);
      }
      displayed = job.events.length;
      if (job.status !== "running") {
        location.reload();
        return;
      }
      heading.textContent = "Execution running";
    } catch (error) {
      heading.textContent = "Progress connection interrupted. Reconnecting…";
    }
    window.setTimeout(update, 750);
  }
  update();
}
