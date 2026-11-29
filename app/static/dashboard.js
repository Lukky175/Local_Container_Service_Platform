const $ = (selector) => document.querySelector(selector);

const presetDetails = {
  low: "3 concurrent workers · 0.20s CPU work per request · 15 second run",
  medium: "6 concurrent workers · 0.45s CPU work per request · 30 second run",
  high: "10 concurrent workers · 0.75s CPU work per request · 45 second run",
};

let previousLoadError = null;
let toastTimer = null;

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 4200);
}

function setClock() {
  $("#localClock").textContent = new Intl.DateTimeFormat(undefined, {
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  }).format(new Date());
}

function healthClass(health, state) {
  if (state !== "running" || health === "unhealthy") return "unhealthy";
  if (health === "starting") return "starting";
  if (health === "healthy") return "healthy";
  return "not-configured";
}

function renderContainers(data) {
  const rows = $("#containerRows");
  if (!data.ok) {
    rows.innerHTML = `<tr><td colspan="3" class="table-empty">${escapeHtml(data.error || "Docker is unavailable.")}</td></tr>`;
    $("#inventoryCount").textContent = "Container inventory unavailable";
    $("#replicaCaption").textContent = "Docker is not responding";
    $("#autoscalerCaption").textContent = "Platform status unavailable";
    return;
  }

  const appContainers = data.containers.filter((item) => item.service === "app");
  const healthy = appContainers.filter((item) => item.state === "running" && item.health === "healthy").length;
  const allHealthy = appContainers.length > 0 && healthy === appContainers.length;
  const runningWithHealth = appContainers.filter((item) => item.state === "running").length;

  $("#replicaCount").textContent = String(data.running_replicas);
  $("#replicaTarget").textContent = `/ ${data.desired_replicas ?? 3} desired`;
  $("#healthyCount").textContent = String(healthy);
  $("#healthSuffix").textContent = `/ ${appContainers.length} replicas`;
  $("#replicaCaption").textContent = data.running_replicas === data.desired_replicas
    ? "All requested replicas are running" : `${data.running_containers} platform containers running`;
  $("#healthCaption").textContent = allHealthy
    ? "All app health checks passing" : data.unhealthy_replicas > 0
      ? `${data.unhealthy_replicas} app replica${data.unhealthy_replicas === 1 ? "" : "s"} need attention`
      : runningWithHealth < appContainers.length ? "Waiting for app health checks" : "No healthy app replicas yet";
  const dot = $("#healthDot");
  dot.classList.toggle("failed", data.unhealthy_replicas > 0);
  dot.classList.toggle("degraded", data.unhealthy_replicas === 0 && !allHealthy);
  $("#inventoryCount").textContent = `${data.running_containers} of ${data.containers.length} platform containers running · ${data.running_replicas} app replicas`;
  $("#lastUpdated").textContent = `Last refresh ${new Date(data.updated_at).toLocaleTimeString()}`;
  $("#autoscalerCaption").textContent = data.autoscaler_running
    ? "Process running · verify metric logs in console" : "Autoscaler process is not running";

  if (!data.containers.length) {
    rows.innerHTML = `<tr><td colspan="3" class="table-empty">No project containers found. Check Docker Desktop startup.</td></tr>`;
    return;
  }

  rows.innerHTML = data.containers.map((item) => {
    const badgeClass = healthClass(item.health, item.state);
    const healthText = item.state !== "running" ? item.state : item.health;
    const glyph = item.service === "app" ? "A" : item.service.slice(0, 1).toUpperCase();
    return `<tr>
      <td><div class="container-cell"><span class="container-glyph">${escapeHtml(glyph)}</span><span class="container-meta"><b class="container-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</b><span class="container-service">${escapeHtml(item.service)}</span></span></div></td>
      <td><span class="uptime-value" title="Started ${escapeHtml(item.started_at || "not available")}">${escapeHtml(item.uptime)}</span></td>
      <td><span class="health-badge ${badgeClass}"><i></i>${escapeHtml(healthText)}</span></td>
    </tr>`;
  }).join("");
}

function renderDistribution(counts) {
  const target = $("#distribution");
  const entries = Object.entries(counts || {}).sort((a, b) => b[1] - a[1]);
  if (!entries.length) {
    target.innerHTML = `<div class="empty-distribution"><span class="empty-symbol">↗</span><span>Start a load run to see which replicas receive traffic.</span></div>`;
    return;
  }
  const max = Math.max(...entries.map((entry) => entry[1]));
  target.innerHTML = entries.map(([identity, count]) => {
    const width = Math.max(4, Math.round((count / max) * 100));
    return `<div class="distribution-row"><span class="distribution-name" title="${escapeHtml(identity)}">${escapeHtml(identity)}</span><span class="distribution-track"><span class="distribution-bar" style="width:${width}%"></span></span><span class="distribution-count">${count}</span></div>`;
  }).join("");
}

function renderLoad(data) {
  const total = data.successful + data.failed;
  const rate = data.elapsed_seconds > 0 ? (data.successful / data.elapsed_seconds).toFixed(1) : "0.0";
  $("#requestCount").textContent = total.toLocaleString();
  $("#requestRate").textContent = `${rate} req/s avg`;
  $("#failedCount").textContent = `${data.failed.toLocaleString()} failed`;
  $("#loadStatus").textContent = data.active ? `${data.intensity} run in progress` : total ? "Last run complete" : "Ready for traffic";
  renderDistribution(data.served_by);

  const button = $("#generateButton");
  button.disabled = data.active;
  $("#buttonLabel").textContent = data.active ? "Generating traffic…" : "Generate load";
  const progress = $("#runProgress");
  const hasRun = Boolean(data.started_at);
  progress.hidden = !hasRun;
  if (hasRun) {
    const duration = data.duration_seconds || 15;
    const elapsed = Math.min(duration, data.elapsed_seconds || 0);
    const percent = Math.min(100, Math.round((elapsed / duration) * 100));
    $("#progressBar").style.width = `${percent}%`;
    $("#progressLabel").textContent = data.active ? `${data.intensity.toUpperCase()} LOAD · RUNNING` : "LOAD RUN · COMPLETE";
    $("#progressTime").textContent = `${Math.floor(elapsed)} / ${duration}s`;
  }
  if (data.last_error && data.last_error !== previousLoadError && !data.active) {
    showToast(`Some requests could not reach the service: ${data.last_error}`);
  }
  previousLoadError = data.last_error;
}

async function refreshContainers() {
  const button = $("#refreshButton");
  button.classList.add("is-refreshing");
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    const data = await response.json();
    renderContainers(data);
  } catch (error) {
    renderContainers({ ok: false, error: "The local dashboard could not reach Docker." });
  } finally {
    button.classList.remove("is-refreshing");
  }
}

async function refreshLoad() {
  try {
    const response = await fetch("/api/load", { cache: "no-store" });
    renderLoad(await response.json());
  } catch (_error) {
    // Keep the page usable if a background poll briefly fails.
  }
}

async function startLoad() {
  const button = $("#generateButton");
  button.disabled = true;
  try {
    const response = await fetch("/api/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ intensity: $("#intensity").value }),
    });
    const result = await response.json();
    if (!response.ok) showToast(result.error || "Could not start the load run.");
    await refreshLoad();
  } catch (_error) {
    showToast("The dashboard could not start a load run. Is run.py still active?");
  } finally {
    if (!$("#runProgress").hidden) button.disabled = true;
    else button.disabled = false;
  }
}

$("#intensity").addEventListener("change", (event) => {
  $("#presetNote").textContent = presetDetails[event.target.value];
});
$("#generateButton").addEventListener("click", startLoad);
$("#refreshButton").addEventListener("click", refreshContainers);

setClock();
refreshContainers();
refreshLoad();
setInterval(setClock, 1000);
setInterval(refreshContainers, 3000);
setInterval(refreshLoad, 900);
