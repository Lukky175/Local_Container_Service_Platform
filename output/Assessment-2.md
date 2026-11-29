# Assessment 2 - Deliverable 1

## Finalized project title

**Local Container Service Platform with Load Balancing**

This local demonstration runs a Flask dummy service as multiple Docker Compose replicas. Traefik provides one HTTP entry point and distributes requests across healthy replicas. A small control dashboard starts continuous load until the presenter clicks Stop, shows which replica served each request, reports container uptime and health, and provides live Prometheus/Grafana monitoring and autoscaling.

## Problem and project boundary

Running several copies of one service is useful only when a user can see how requests reach them and whether they remain healthy. This deliverable makes that behavior easy to demonstrate from one local dashboard and one startup command. It targets Windows with Docker Desktop and Linux containers. It is a learning platform, not a production orchestration or security boundary.

## Architecture

The design uses a small host-side Python control panel and the existing containerized data plane. The control panel uses only Python's standard library; it starts Compose, reads container metadata through the Docker CLI, runs the autoscaler, and sends continuous test requests through Traefik until Stop is clicked. The app replicas remain behind Traefik and do not receive Docker socket access.

```text
Teacher / student browser
   |  http://127.0.0.1:8500 (control panel)
   v
run.py - local UI/API, container inventory, continuous load coordinator
   |                         |                     |
   | Docker Compose CLI      | HTTP load           | existing autoscaler process
   v                         v                     v
Docker Compose ----------> Traefik ------------> Flask replicas
                              |                       |
                              +--> Prometheus <--- cAdvisor
                                      |
                                      +--> Grafana
```

**Data/persistence:** The dashboard has no application database. Container state and uptime come from Docker at refresh time; load-distribution counts are in-memory for the current run. Prometheus stores time-series data, and Grafana uses the existing named volume. Stopping the stack with `docker compose down` preserves that volume.

## Major components

| Area | Component | Responsibility |
|---|---|---|
| UI | Browser dashboard | Starts load, chooses intensity, refreshes status, displays replicas, health, uptime, and request distribution. |
| Control logic | `run.py` | Starts the stack and autoscaler, serves the local dashboard/API, obtains Docker state, and coordinates bounded requests. |
| Service logic | Flask app replicas | Return a unique runtime identity, serve `/api`, `/health`, `/metrics`, and bounded `/work` requests. |
| Routing | Traefik | Publishes port 80, discovers app replicas, balances requests, and checks `/health`. |
| Monitoring | Prometheus, cAdvisor, Grafana | Collects application/container metrics and provides visualization. |
| Scaling | Existing Python autoscaler | Evaluates Prometheus CPU metrics and adjusts Compose app replicas within configured bounds. |
| Persistence | Docker named volume | Preserves Grafana data; no relational or document database is used. |

## Demonstration feature set

1. One command starts the local Compose platform with three initial app replicas and the autoscaler.
2. The dashboard shows running app replica count, container names, uptime, and health state, with a manual refresh control.
3. A continuous load action offers low, medium, and high concurrency presets and sends requests through Traefik to `/work` until the presenter clicks Stop.
4. The dashboard summarizes successful/failed requests and their distribution by serving container, making load balancing visible.
5. The existing health endpoints and Docker/Traefik health checks remain visible as per-container status; health is not represented as automatic recovery.
6. The dashboard provides links to the service, Prometheus, Grafana, Traefik, and cAdvisor, with live CPU, memory, and request-rate charts.
7. Presets request starting replica floors of 3/4/6; CPU policy scales within 3-10 replicas. One-second checks scale up after two samples above 65% CPU and scale down after six samples below 25%, with a two-second cooldown.
8. Docker health checks are configured for Traefik, app replicas, Prometheus, Grafana, and cAdvisor; host ports and local-only bindings are documented in the README.

### Intended users

- **Student / presenter:** starts the whole demonstration and explains routing, health, monitoring, and scaling.
- **Instructor / assessor:** observes a repeatable demonstration and can identify the replica that served each request.
- **Local operator:** checks whether the stack is running and whether any replica is unhealthy.
- **API client:** sends requests to the stable Traefik entry point at `http://localhost`.

## Component interfaces

| Interface | Method | Purpose |
|---|---|---|
| Dashboard `/` | GET | Serve the browser control panel on `http://127.0.0.1:8500`. |
| Dashboard `/api/status` | GET | Return app replica and platform container names, state, health, start time, and uptime. |
| Dashboard `/api/load` | POST | Start continuous load for a validated intensity preset; reject a second run while one is active. |
| Dashboard `/api/load` | GET | Return active/last run state, success/failure counts, and per-container request counts. |
| Dashboard `/api/load/stop` | POST | Stop active workers and return the autoscaling floor to three replicas. |
| Dashboard `/api/metrics` | GET | Query Prometheus for current per-replica CPU/memory and Traefik request rate. |
| Service `/api` | GET | Return service name, container identity, hostname, and timestamp. |
| Service `/health` | GET | Return the app instance health response. |
| Service `/metrics` | GET | Export Prometheus application metrics. |
| Service `/work` | GET | Perform bounded CPU work and return the serving container identity. |
| Monitoring UIs | HTTP | Prometheus at 9090, Grafana at 3000, Traefik dashboard/metrics at 8080, and cAdvisor at 8081. |

### Load presets and safeguards

Each preset is server-validated; the browser cannot supply arbitrary worker counts or work durations. Presets use low (3 workers, 0.20 seconds of work, 3-replica starting floor), medium (6, 0.45 seconds, 4-replica floor), and high (10, 0.75 seconds, 6-replica floor). Load continues until Stop is clicked. Work remains capped by the service endpoint, overlapping runs are rejected, and autoscaling remains bounded to 3-10 replicas. CPU policy uses one-second checks, two consecutive high samples above 65%, six low samples below 25%, and a two-second cooldown.

## Four-day delivery scope

The minimal feature plan for the four-day first deliverable is:

1. **Day 1:** Make one startup command build the Compose stack with three identifiable service replicas and start the dashboard.
2. **Day 2:** Add bounded load presets and show per-replica request distribution through Traefik.
3. **Day 3:** Add container inventory, uptime, health reporting, dashboard links, and automatic autoscaler startup.
4. **Day 4:** Walk through startup, refresh, health, load distribution, and monitoring; capture evidence and verify autoscaler metrics on Docker Desktop.

## Technology stack

- **Programming languages:** Python 3, HTML, CSS, and browser JavaScript.
- **Application:** Flask and `prometheus-client` inside the app containers; Python standard-library `http.server`, `urllib`, and `subprocess` for `run.py`.
- **Containerization and networking:** Docker, Docker Compose, Traefik v3.
- **Monitoring:** Prometheus, cAdvisor, Grafana.
- **Database:** none for the application; Grafana uses its existing named Docker volume.
- **External software:** Docker Desktop with Linux containers and a Docker Compose v2 plugin.

## Assumptions, constraints, and exclusions

- Docker Desktop is already installed and running; ports 80, 3000, 8080, 8081, 8500, and 9090 are available. Compose binds published ports to loopback.
- The initial app replica count is three; the existing autoscaler keeps its configured minimum/maximum and CPU thresholds.
- `run.py` runs from the project root and uses the same Python interpreter to launch the standard-library autoscaler script.
- The demo is local-only. Docker CLI access stays in the host-side `run.py`; the app containers do not mount the Docker socket.
- Container health reports readiness. It does not claim that an unhealthy container is restarted or replaced automatically.
- CPU metrics and scaling decisions should be observed on the target Docker Desktop setup; container creation time depends on local Docker resources.
- Cloud deployment, authentication, multi-user access, persistent dashboard analytics, and production-grade scheduling are out of scope.

## Acceptance evidence

The deliverable is reviewable when `python run.py` starts the stack, the dashboard displays three distinct app containers with health/uptime, a load run records requests against multiple serving identities, and Prometheus/Grafana remain reachable. CPU labels and live scaling decisions should be demonstrated with Prometheus and autoscaler logs before they are described as verified.

## Unit-test design

The following unit cases should be automated in a later test suite with Docker CLI calls and HTTP requests mocked; no live Docker daemon is required for these cases.

| Area | Case | Expected result |
|---|---|---|
| Uptime | Format durations below a minute, across an hour, and across a day. | Compact, non-negative duration string. |
| Inventory | Inspect running, stopped, and unhealthy app containers plus support services. | Running count, app replica count, health totals, names, and uptimes are classified correctly. |
| Presets | Submit low/medium/high and an unknown load intensity. | Each known preset uses its fixed worker/work/duration values; unknown values are rejected. |
| Concurrency | Start a second load while the first is active. | Second run is rejected and the first run's counters remain intact. |
| Distribution | Return successful work responses with different container identities and one failed request. | Per-container successes and total failures are counted separately. |
| API validation | Send invalid JSON and unsupported paths. | Client receives a structured 400 or 404 response without terminating the server. |
| Shutdown | Request coordinator stop during a load run. | Workers stop issuing new requests and mark the run complete. |
