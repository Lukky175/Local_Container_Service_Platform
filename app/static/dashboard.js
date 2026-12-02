const $ = (selector) => document.querySelector(selector);
const palette = ["#72df91", "#a9d66f", "#51bd82", "#8bc79c", "#d1c05c", "#529b72", "#aed49a", "#4d8663", "#a6c977", "#62c4a4"];
const presetDetails = {
  low: "3 concurrent workers · 0.20s CPU work per request · 3 replica starting floor",
  medium: "6 concurrent workers · 0.45s CPU work per request · 4 replica starting floor",
  high: "10 concurrent workers · 0.75s CPU work per request · 6 replica starting floor",
};

const history = { cpu: [], memory: [], requests: [] };
let previousLoadError = null;
let toastTimer = null;
let statusBusy = false;
let loadBusy = false;
let metricsBusy = false;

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
  $("#replicaTarget").textContent = `/ ${data.max_replicas ?? 10} max`;
  $("#healthyCount").textContent = String(healthy);
  $("#healthSuffix").textContent = `/ ${appContainers.length} replicas`;
  $("#replicaCaption").textContent = `Autoscaler floor ${data.replica_floor ?? 3} · ${data.running_containers} platform containers running`;
  $("#healthCaption").textContent = allHealthy
    ? "All app health checks passing" : data.unhealthy_replicas > 0
      ? `${data.unhealthy_replicas} app replica${data.unhealthy_replicas === 1 ? "" : "s"} need attention`
      : runningWithHealth < appContainers.length ? "Waiting for app health checks" : "No healthy app replicas yet";
  const dot = $("#healthDot");
  dot.classList.toggle("failed", data.unhealthy_replicas > 0);
  dot.classList.toggle("degraded", data.unhealthy_replicas === 0 && !allHealthy);
  $("#inventoryCount").textContent = `${data.running_containers} of ${data.containers.length} platform containers running · ${data.running_replicas} app replicas`;
  $("#lastUpdated").textContent = `Last refresh: ${new Date(data.updated_at).toLocaleTimeString()}`;
  $("#autoscalerCaption").textContent = data.autoscaler_running
    ? "Process active · load floors + CPU policy" : "Autoscaler process is not running";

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
  target.innerHTML = entries.map(([identity, count], index) => {
    const width = Math.max(4, Math.round((count / max) * 100));
    return `<div class="distribution-row"><span class="distribution-name" title="${escapeHtml(identity)}">${escapeHtml(identity)}</span><span class="distribution-track"><span class="distribution-bar" style="width:${width}%;background:${palette[index % palette.length]}"></span></span><span class="distribution-count">${count}</span></div>`;
  }).join("");
}

function renderLoad(data) {
  const total = data.successful + data.failed;
  const rate = data.elapsed_seconds > 0 ? (data.successful / data.elapsed_seconds).toFixed(1) : "0.0";
  $("#requestCount").textContent = total.toLocaleString();
  $("#requestRate").textContent = `${rate} req/s avg`;
  $("#failedCount").textContent = `${data.failed.toLocaleString()} failed`;
  $("#loadStatus").textContent = data.active
    ? data.stopping ? "Stopping workers" : `${data.intensity} load running`
    : total ? "Last run stopped" : "Ready for traffic";
  renderDistribution(data.served_by);

  $("#generateButton").disabled = data.active;
  $("#intensity").disabled = data.active;
  $("#buttonLabel").textContent = data.active ? "Load running" : "Generate load";
  $("#runState").hidden = !data.active;
  $("#stopButton").hidden = !data.active;
  $("#stopButton").disabled = Boolean(data.stopping);
  $("#stopLabel").textContent = data.stopping ? "Stopping…" : "Stop load";
  if (data.active) {
    $("#runStateLabel").textContent = data.stopping ? "STOPPING WORKERS" : `CONTINUOUS LOAD · ${data.intensity.toUpperCase()}`;
    $("#runStateDetail").textContent = data.stopping
      ? "Letting in-flight requests finish…"
      : `${data.workers} workers · replica floor ${data.replica_floor} · running until stopped`;
  }
  if (data.last_error && data.last_error !== previousLoadError && !data.active) {
    showToast(`Some requests could not reach the service: ${data.last_error}`);
  }
  previousLoadError = data.last_error;
}

function makeSvgElement(name, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, String(value)));
  return element;
}

function drawChart(svgSelector, legendSelector, samples, unit, singleSeries = false) {
  const svg = $(svgSelector);
  const legend = $(legendSelector);
  svg.replaceChildren();
  legend.replaceChildren();
  const names = singleSeries
    ? ["Throughput"]
    : [...new Set(samples.flatMap((sample) => Object.keys(sample.values)))].sort();
  if (!samples.length || !names.length) {
    const empty = makeSvgElement("text", { x: 400, y: 96, "text-anchor": "middle", class: "chart-empty" });
    empty.textContent = "Waiting for Prometheus samples…";
    svg.append(empty);
    return;
  }

  const box = { left: 47, top: 9, right: 14, bottom: 25 };
  const width = 800 - box.left - box.right;
  const height = 190 - box.top - box.bottom;
  const allValues = samples.flatMap((sample) => Object.values(sample.values)).filter(Number.isFinite);
  const observedMax = Math.max(0, ...allValues);
  let scaleMax;
  if (unit === "%") scaleMax = Math.max(100, Math.ceil(observedMax / 25) * 25);
  else if (unit === "MiB") scaleMax = Math.max(32, Math.ceil(observedMax / 32) * 32);
  else scaleMax = Math.max(1, Math.ceil(observedMax * 1.2 * 2) / 2);

  for (let tick = 0; tick <= 4; tick += 1) {
    const y = box.top + (height * tick) / 4;
    const value = scaleMax * (1 - tick / 4);
    svg.append(makeSvgElement("line", { x1: box.left, x2: box.left + width, y1: y, y2: y, class: "chart-gridline" }));
    const label = makeSvgElement("text", { x: box.left - 8, y: y + 3, "text-anchor": "end", class: "chart-axis-label" });
    label.textContent = unit === "%" ? `${Math.round(value)}%` : value.toFixed(unit === "req/s" ? 1 : 0);
    svg.append(label);
  }

  const timeLabels = ["−2m", "−1m", "NOW"];
  timeLabels.forEach((text, index) => {
    const x = box.left + (width * index) / (timeLabels.length - 1);
    const label = makeSvgElement("text", { x, y: 184, "text-anchor": index === 0 ? "start" : index === 2 ? "end" : "middle", class: "chart-axis-label" });
    label.textContent = text;
    svg.append(label);
  });

  names.forEach((name, seriesIndex) => {
    const points = samples.map((sample, sampleIndex) => {
      const value = singleSeries ? sample.values.Throughput : sample.values[name];
      if (!Number.isFinite(value)) return null;
      const x = box.left + (width * sampleIndex) / Math.max(1, samples.length - 1);
      const y = box.top + height * (1 - Math.max(0, value) / scaleMax);
      return `${sampleIndex === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    }).filter(Boolean);
    if (points.length) svg.append(makeSvgElement("path", {
      d: points.join(" "),
      stroke: palette[seriesIndex % palette.length],
      class: "chart-series-line",
    }));

    const item = document.createElement("span");
    item.className = "legend-item";
    const swatch = document.createElement("i");
    swatch.className = "legend-swatch";
    swatch.style.background = palette[seriesIndex % palette.length];
    const label = document.createElement("span");
    label.textContent = name;
    item.append(swatch, label);
    legend.append(item);
  });
}

function recordMetricSnapshot(data) {
  const byName = (items) => Object.fromEntries((items || []).map((item) => [item.name, item.value]));
  history.cpu.push({ time: Date.now(), values: byName(data.cpu_percent_per_core) });
  history.memory.push({ time: Date.now(), values: byName(data.memory_megabytes) });
  history.requests.push({ time: Date.now(), values: { Throughput: data.request_rate } });
  Object.keys(history).forEach((key) => { history[key] = history[key].slice(-60); });
  drawChart("#cpuChart", "#cpuLegend", history.cpu, "%");
  drawChart("#memoryChart", "#memoryLegend", history.memory, "MiB");
  drawChart("#requestChart", "#requestLegend", history.requests, "req/s", true);
}

async function refreshContainers() {
  if (statusBusy) return;
  statusBusy = true;
  const button = $("#refreshButton");
  button.classList.add("is-refreshing");
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    renderContainers(await response.json());
  } catch (_error) {
    renderContainers({ ok: false, error: "The local dashboard could not reach Docker." });
  } finally {
    statusBusy = false;
    button.classList.remove("is-refreshing");
  }
}

async function refreshLoad() {
  if (loadBusy) return;
  loadBusy = true;
  try {
    const response = await fetch("/api/load", { cache: "no-store" });
    renderLoad(await response.json());
  } catch (_error) {
    // Keep the controls usable when a poll briefly misses the local service.
  } finally {
    loadBusy = false;
  }
}

async function refreshMetrics() {
  if (metricsBusy) return;
  metricsBusy = true;
  try {
    const response = await fetch("/api/metrics", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "Prometheus is still starting.");
    recordMetricSnapshot(data);
  } catch (_error) {
    // A line chart begins drawing when Prometheus returns its first valid sample.
  } finally {
    metricsBusy = false;
  }
}

async function startLoad() {
  $("#generateButton").disabled = true;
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
    showToast("Could not start load. Make sure run.py is still active.");
    $("#generateButton").disabled = false;
  }
}

async function stopLoad() {
  $("#stopButton").disabled = true;
  $("#stopLabel").textContent = "Stopping…";
  try {
    const response = await fetch("/api/load/stop", { method: "POST" });
    const result = await response.json();
    if (!response.ok) showToast(result.error || "Could not stop the load run.");
    await refreshLoad();
  } catch (_error) {
    showToast("Could not stop load. Check that run.py is still active.");
    $("#stopButton").disabled = false;
    $("#stopLabel").textContent = "Stop load";
  }
}

$("#intensity").addEventListener("change", (event) => {
  $("#presetNote").textContent = presetDetails[event.target.value];
});
$("#generateButton").addEventListener("click", startLoad);
$("#stopButton").addEventListener("click", stopLoad);
$("#refreshButton").addEventListener("click", refreshContainers);

setClock();
refreshContainers();
refreshLoad();
refreshMetrics();
setInterval(setClock, 1000);
setInterval(refreshContainers, 2000);
setInterval(refreshLoad, 900);
setInterval(refreshMetrics, 2500);
